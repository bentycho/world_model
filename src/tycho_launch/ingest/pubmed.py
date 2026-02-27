"""PubMed / PubMed Central ingestion pipeline.

Fetches scientific publications linked to clinical trials (by NCT ID) or by
free-text query, retrieves full text from PMC when available, and stores
Publication rows in the database.

Data sources:
  - NCBI E-utilities (esearch + efetch) for PubMed metadata and abstracts
  - PMC E-utilities for open-access full text

Rate limits:
  - Without NCBI_API_KEY: 3 requests/second
  - With NCBI_API_KEY: 10 requests/second
  Set NCBI_API_KEY in .env for production use.

Idempotency:
  Publications are matched by pmid (UNIQUE constraint). Re-runs update
  metadata but preserve existing extractions.
"""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy.orm import Session

from tycho_launch.config import settings
from tycho_launch.db.models import (
    ClinicalTrial,
    IngestionRun,
    Publication,
    SourceDocument,
    TrialPublication,
)
from tycho_launch.ingest.base import BaseIngester

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
NCT_RE = re.compile(r"NCT\d{8}", re.IGNORECASE)

# Minimal delay between NCBI requests to stay within rate limits
_REQUEST_DELAY_S = 0.4  # ~2.5 req/s without key; polite ceiling


class PubMedIngester(BaseIngester):
    """Ingests publications from PubMed / PMC linked to clinical trials.

    Parameters
    ----------
    session:
        SQLAlchemy session.
    client:
        Optional pre-built httpx client (used in tests to inject mocks).
    """

    source_name = "pubmed"

    def __init__(self, session: Session, client: httpx.Client | None = None) -> None:
        super().__init__(session)
        self._client = client

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=30.0)
        return self._client

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ingest(  # type: ignore[override]
        self,
        *,
        nct_id: str | None = None,
        query: str | None = None,
        limit: int = 20,
        link_to_trial: bool = True,
        **kwargs: Any,
    ) -> IngestionRun:
        """Fetch publications and store in DB.

        Parameters
        ----------
        nct_id:
            If provided, search PubMed for papers mentioning this NCT ID and
            link them to the corresponding ClinicalTrial row.
        query:
            Free-text PubMed query (used when nct_id is not given, or combined
            with nct_id for refinement).
        limit:
            Maximum number of publications to fetch.
        link_to_trial:
            When True and nct_id is supplied, create TrialPublication links
            for each fetched publication.
        """
        if not nct_id and not query:
            raise ValueError("At least one of nct_id or query must be provided.")

        run = IngestionRun(
            source_name=self.source_name,
            started_at=datetime.utcnow(),
            status="running",
            number_fetched=0,
            number_created=0,
            number_updated=0,
            errors_count=0,
        )
        self.session.add(run)
        self.session.flush()

        try:
            search_term = self._build_search_term(nct_id, query)
            pmids = self._esearch(search_term, limit)
            run.number_fetched = len(pmids)

            trial: ClinicalTrial | None = None
            if nct_id and link_to_trial:
                trial = self.session.query(ClinicalTrial).filter_by(nct_id=nct_id).first()

            for pmid in pmids:
                try:
                    pub = self._fetch_and_upsert_publication(pmid, run)
                    if trial and pub:
                        self._link_trial_publication(trial, pub)
                except Exception:
                    run.errors_count += 1

            run.status = "completed"
            run.completed_at = datetime.utcnow()
            self.session.commit()

        except Exception as exc:
            run.status = "failed"
            run.errors_count += 1
            run.completed_at = datetime.utcnow()
            self.session.commit()
            raise RuntimeError(f"PubMed ingestion failed: {exc}") from exc

        return run

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_search_term(self, nct_id: str | None, query: str | None) -> str:
        parts: list[str] = []
        if nct_id:
            parts.append(nct_id)
        if query:
            parts.append(query)
        return " AND ".join(parts)

    def _esearch(self, term: str, limit: int) -> list[str]:
        """Search PubMed and return a list of PMIDs."""
        params: dict[str, Any] = {
            "db": "pubmed",
            "term": term,
            "retmax": limit,
            "retmode": "json",
        }
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key

        time.sleep(_REQUEST_DELAY_S)
        resp = self.client.get(f"{EUTILS_BASE}/esearch.fcgi", params=params)
        resp.raise_for_status()
        data = resp.json()
        return data.get("esearchresult", {}).get("idlist", [])

    def _fetch_and_upsert_publication(
        self, pmid: str, run: IngestionRun
    ) -> Publication | None:
        """Fetch full PubMed record and upsert Publication row."""
        record = self._efetch_pubmed(pmid)
        if not record:
            run.errors_count += 1
            return None

        # Store raw XML as source document
        source_doc = SourceDocument(
            source_name=self.source_name,
            source_url=f"{EUTILS_BASE}/efetch.fcgi?db=pubmed&id={pmid}&retmode=xml",
            retrieved_at=datetime.utcnow(),
            raw_json={"pmid": pmid, "raw_xml_length": len(record.get("raw_xml", ""))},
        )
        self.session.add(source_doc)
        self.session.flush()

        pmc_id = record.get("pmc_id")
        full_text: str | None = None
        if pmc_id:
            full_text = self._fetch_pmc_full_text(pmc_id)

        existing: Publication | None = (
            self.session.query(Publication).filter_by(pmid=pmid).first()
        )

        nct_ids = self._extract_nct_ids(record.get("abstract", "") or "")
        if full_text:
            nct_ids |= self._extract_nct_ids(full_text)

        if existing:
            existing.pmc_id = pmc_id or existing.pmc_id
            existing.title = record.get("title") or existing.title
            existing.authors = record.get("authors") or existing.authors
            existing.journal = record.get("journal") or existing.journal
            existing.publication_year = record.get("year") or existing.publication_year
            existing.publication_date = record.get("pub_date") or existing.publication_date
            existing.abstract = record.get("abstract") or existing.abstract
            existing.doi = record.get("doi") or existing.doi
            if full_text:
                existing.full_text = full_text
                existing.has_full_text = True
            existing.nct_ids_mentioned = list(nct_ids)
            existing.source_document_id = source_doc.id
            existing.updated_at = datetime.utcnow()
            run.number_updated += 1
            return existing
        else:
            pub = Publication(
                pmid=pmid,
                pmc_id=pmc_id,
                doi=record.get("doi"),
                title=record.get("title"),
                authors=record.get("authors", []),
                journal=record.get("journal"),
                publication_year=record.get("year"),
                publication_date=record.get("pub_date"),
                abstract=record.get("abstract"),
                full_text=full_text,
                has_full_text=bool(full_text),
                nct_ids_mentioned=list(nct_ids),
                source_document_id=source_doc.id,
            )
            self.session.add(pub)
            self.session.flush()
            run.number_created += 1
            return pub

    def _efetch_pubmed(self, pmid: str) -> dict[str, Any] | None:
        """Fetch and parse a single PubMed record from the NCBI XML API."""
        params: dict[str, Any] = {
            "db": "pubmed",
            "id": pmid,
            "retmode": "xml",
            "rettype": "abstract",
        }
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key

        time.sleep(_REQUEST_DELAY_S)
        resp = self.client.get(f"{EUTILS_BASE}/efetch.fcgi", params=params)
        resp.raise_for_status()

        return self._parse_pubmed_xml(resp.text, pmid)

    def _parse_pubmed_xml(self, xml_text: str, pmid: str) -> dict[str, Any] | None:
        """Parse PubMed XML efetch response into a flat dict."""
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return None

        article = root.find(".//PubmedArticle")
        if article is None:
            return None

        citation = article.find(".//MedlineCitation")
        if citation is None:
            return None

        art = citation.find("Article")
        if art is None:
            return None

        # Title
        title_el = art.find("ArticleTitle")
        title = _xml_text(title_el)

        # Abstract
        abstract_texts = art.findall(".//AbstractText")
        abstract = " ".join(_xml_text(a) for a in abstract_texts if _xml_text(a))

        # Journal
        journal_el = art.find(".//Journal/Title")
        journal = _xml_text(journal_el)

        # Authors
        authors: list[str] = []
        for author in art.findall(".//Author"):
            last = _xml_text(author.find("LastName"))
            fore = _xml_text(author.find("ForeName")) or _xml_text(author.find("Initials"))
            if last:
                authors.append(f"{last}, {fore}".strip(", "))

        # Publication date
        pub_date_el = art.find(".//Journal/JournalIssue/PubDate")
        year: int | None = None
        pub_date: str | None = None
        if pub_date_el is not None:
            year_el = pub_date_el.find("Year")
            month_el = pub_date_el.find("Month")
            if year_el is not None:
                year = int(year_el.text) if year_el.text else None
                pub_date = year_el.text
                if month_el is not None and month_el.text:
                    pub_date = f"{pub_date}-{month_el.text}"

        # DOI
        doi: str | None = None
        for id_el in art.findall(".//ELocationID"):
            if id_el.get("EIdType") == "doi":
                doi = id_el.text

        # PMC ID from PubmedData
        pmc_id: str | None = None
        for id_el in article.findall(".//ArticleId"):
            if id_el.get("IdType") == "pmc":
                pmc_id = id_el.text
                if pmc_id and not pmc_id.startswith("PMC"):
                    pmc_id = f"PMC{pmc_id}"

        return {
            "pmid": pmid,
            "pmc_id": pmc_id,
            "doi": doi,
            "title": title,
            "authors": authors,
            "journal": journal,
            "year": year,
            "pub_date": pub_date,
            "abstract": abstract or None,
            "raw_xml": xml_text[:500],  # truncated for source_doc storage
        }

    def _fetch_pmc_full_text(self, pmc_id: str) -> str | None:
        """Attempt to fetch full text from PMC for open-access articles."""
        numeric_id = pmc_id.lstrip("PMCpmc")
        params: dict[str, Any] = {
            "db": "pmc",
            "id": numeric_id,
            "retmode": "xml",
        }
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key

        try:
            time.sleep(_REQUEST_DELAY_S)
            resp = self.client.get(f"{EUTILS_BASE}/efetch.fcgi", params=params)
            if resp.status_code == 404 or not resp.text.strip():
                return None
            resp.raise_for_status()
            return self._extract_text_from_pmc_xml(resp.text)
        except httpx.HTTPStatusError:
            return None

    def _extract_text_from_pmc_xml(self, xml_text: str) -> str | None:
        """Extract readable text content from PMC XML (JATS format)."""
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return None

        # Collect text from body sections
        parts: list[str] = []
        for body in root.iter("body"):
            for elem in body.iter():
                if elem.tag in ("p", "title", "sec"):
                    text = "".join(elem.itertext()).strip()
                    if text:
                        parts.append(text)

        if not parts:
            return None
        return "\n\n".join(parts)

    def _link_trial_publication(
        self, trial: ClinicalTrial, pub: Publication
    ) -> None:
        """Create a TrialPublication link if one doesn't already exist."""
        existing = (
            self.session.query(TrialPublication)
            .filter_by(clinical_trial_id=trial.id, publication_id=pub.id)
            .first()
        )
        if not existing:
            link = TrialPublication(
                clinical_trial_id=trial.id,
                publication_id=pub.id,
                relationship_type="primary_result",
            )
            self.session.add(link)

    @staticmethod
    def _extract_nct_ids(text: str) -> set[str]:
        """Find all NCT identifiers in a block of text."""
        return {m.upper() for m in NCT_RE.findall(text)}


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def _xml_text(el: ET.Element | None) -> str:
    """Return concatenated text from an XML element (handles mixed content)."""
    if el is None:
        return ""
    return "".join(el.itertext()).strip()

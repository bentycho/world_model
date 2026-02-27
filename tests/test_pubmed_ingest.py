"""Tests for the PubMed ingestion pipeline.

Uses an in-memory SQLite database and mocked HTTP responses so no network
calls are made.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from tycho_launch.db.models import ClinicalTrial, Publication, TrialPublication
from tycho_launch.ingest.pubmed import PubMedIngester

# ---------------------------------------------------------------------------
# Minimal PubMed XML fixture
# ---------------------------------------------------------------------------

_PUBMED_XML = """\
<?xml version="1.0" ?>
<!DOCTYPE PubmedArticleSet SYSTEM "http://dtd.nlm.nih.gov/ncbi/pubmed/out/pubmed_230101.dtd">
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <Article>
        <ArticleTitle>Pembrolizumab vs Placebo in NSCLC: KEYNOTE-024 Results</ArticleTitle>
        <Abstract>
          <AbstractText>
            Pembrolizumab significantly improved PFS and OS compared to chemotherapy in
            treatment-naive NSCLC patients with PD-L1 TPS &gt;= 50%.
            NCT02142738 was the registered identifier. HR for PFS 0.50, 95% CI 0.37-0.68, p&lt;0.001.
          </AbstractText>
        </Abstract>
        <Journal>
          <Title>New England Journal of Medicine</Title>
          <JournalIssue>
            <PubDate>
              <Year>2016</Year>
              <Month>Oct</Month>
            </PubDate>
          </JournalIssue>
        </Journal>
        <AuthorList>
          <Author>
            <LastName>Reck</LastName>
            <ForeName>Martin</ForeName>
          </Author>
          <Author>
            <LastName>Rodriguez-Abreu</LastName>
            <Initials>D</Initials>
          </Author>
        </AuthorList>
        <ELocationID EIdType="doi">10.1056/NEJMoa1606774</ELocationID>
      </Article>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="pmc">PMC5191158</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
</PubmedArticleSet>
"""

_ESEARCH_RESPONSE = {
    "esearchresult": {
        "idlist": ["27718847"],
        "count": "1",
        "retmax": "20",
        "retstart": "0",
    }
}


def _make_mock_client(esearch_body: dict, efetch_xml: str, pmc_xml: str | None = None) -> MagicMock:
    """Build an httpx.Client mock that serves canned PubMed API responses."""
    client = MagicMock()

    def get_side_effect(url: str, **kwargs):
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        if "esearch" in url:
            resp.json.return_value = esearch_body
            resp.status_code = 200
        elif "efetch" in url:
            params = kwargs.get("params", {})
            if params.get("db") == "pmc":
                if pmc_xml:
                    resp.text = pmc_xml
                    resp.status_code = 200
                else:
                    resp.status_code = 404
                    resp.raise_for_status.side_effect = Exception("404")
            else:
                resp.text = efetch_xml
                resp.status_code = 200
        return resp

    client.get.side_effect = get_side_effect
    return client


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestPubMedIngester:
    def test_ingest_creates_publication(self, session: Session) -> None:
        """A successful ingest creates a Publication row."""
        client = _make_mock_client(_ESEARCH_RESPONSE, _PUBMED_XML)
        ingester = PubMedIngester(session=session, client=client)

        run = ingester.ingest(query="pembrolizumab NSCLC KEYNOTE-024", limit=5)

        assert run.status == "completed"
        assert run.number_fetched == 1
        assert run.number_created == 1

        pub = session.query(Publication).first()
        assert pub is not None
        assert pub.pmid == "27718847"
        assert "Pembrolizumab" in pub.title
        assert pub.journal == "New England Journal of Medicine"
        assert pub.publication_year == 2016
        assert pub.doi == "10.1056/NEJMoa1606774"
        assert pub.pmc_id == "PMC5191158"
        assert len(pub.authors) == 2
        assert "Reck" in pub.authors[0]

    def test_nct_ids_extracted_from_abstract(self, session: Session) -> None:
        """NCT IDs mentioned in the abstract are stored on the publication."""
        client = _make_mock_client(_ESEARCH_RESPONSE, _PUBMED_XML)
        ingester = PubMedIngester(session=session, client=client)
        ingester.ingest(query="pembrolizumab NSCLC", limit=5)

        pub = session.query(Publication).first()
        assert pub is not None
        assert "NCT02142738" in pub.nct_ids_mentioned

    def test_ingest_idempotent(self, session: Session) -> None:
        """Running ingestion twice for the same PMID updates, not duplicates."""
        client = _make_mock_client(_ESEARCH_RESPONSE, _PUBMED_XML)
        ingester = PubMedIngester(session=session, client=client)

        ingester.ingest(query="pembrolizumab NSCLC", limit=5)
        run2 = ingester.ingest(query="pembrolizumab NSCLC", limit=5)

        assert run2.number_updated == 1
        assert run2.number_created == 0
        assert session.query(Publication).count() == 1

    def test_ingest_links_trial(self, session: Session) -> None:
        """When nct_id is provided and trial exists, a TrialPublication link is created."""
        # Insert a trial to link against
        trial = ClinicalTrial(
            nct_id="NCT02142738",
            title="KEYNOTE-024",
            status="COMPLETED",
            phase="Phase 3",
            conditions=["NSCLC"],
            interventions=["pembrolizumab"],
            sponsor="Merck",
        )
        session.add(trial)
        session.flush()

        client = _make_mock_client(_ESEARCH_RESPONSE, _PUBMED_XML)
        ingester = PubMedIngester(session=session, client=client)
        ingester.ingest(nct_id="NCT02142738", limit=5)

        links = session.query(TrialPublication).all()
        assert len(links) == 1
        assert links[0].clinical_trial_id == trial.id
        assert links[0].relationship_type == "primary_result"

    def test_ingest_no_duplicate_trial_links(self, session: Session) -> None:
        """Re-ingesting the same NCT ID does not create duplicate TrialPublication rows."""
        trial = ClinicalTrial(
            nct_id="NCT02142738",
            title="KEYNOTE-024",
            status="COMPLETED",
            phase="Phase 3",
            conditions=["NSCLC"],
            interventions=["pembrolizumab"],
            sponsor="Merck",
        )
        session.add(trial)
        session.flush()

        client = _make_mock_client(_ESEARCH_RESPONSE, _PUBMED_XML)
        ingester = PubMedIngester(session=session, client=client)
        ingester.ingest(nct_id="NCT02142738", limit=5)
        ingester.ingest(nct_id="NCT02142738", limit=5)

        assert session.query(TrialPublication).count() == 1

    def test_empty_search_results(self, session: Session) -> None:
        """Empty PubMed search returns completed run with zero fetched."""
        empty_response = {"esearchresult": {"idlist": [], "count": "0"}}
        client = _make_mock_client(empty_response, "")
        ingester = PubMedIngester(session=session, client=client)

        run = ingester.ingest(query="nonexistent drug xyz999", limit=5)

        assert run.status == "completed"
        assert run.number_fetched == 0
        assert run.number_created == 0
        assert session.query(Publication).count() == 0

    def test_requires_nct_id_or_query(self, session: Session) -> None:
        """Calling ingest without nct_id or query raises ValueError."""
        ingester = PubMedIngester(session=session)
        with pytest.raises(ValueError, match="nct_id or query"):
            ingester.ingest()

    def test_full_text_fetched_from_pmc(self, session: Session) -> None:
        """When a PMC ID is present, full text is fetched and stored."""
        pmc_xml = """
        <article>
          <body>
            <sec><title>Results</title>
              <p>Pembrolizumab improved median PFS from 6.0 to 10.3 months (HR 0.50).</p>
            </sec>
          </body>
        </article>
        """
        client = _make_mock_client(_ESEARCH_RESPONSE, _PUBMED_XML, pmc_xml=pmc_xml)
        ingester = PubMedIngester(session=session, client=client)
        ingester.ingest(query="pembrolizumab", limit=5)

        pub = session.query(Publication).first()
        assert pub is not None
        assert pub.has_full_text
        assert pub.full_text is not None
        assert "HR 0.50" in pub.full_text

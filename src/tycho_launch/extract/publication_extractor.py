"""Claude-powered extraction of structured clinical trial data from publications.

The extractor sends publication text (full text preferred, abstract fallback)
to Claude using tool use to guarantee structured JSON output.  The result is
validated as a PublicationExtractionResult and stored in PublicationExtraction.

Extraction version: 1.0.0
Model: configurable via EXTRACTION_MODEL env var (default: claude-haiku-4-5-20251001)
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from tycho_launch.config import settings
from tycho_launch.db.models import Publication, PublicationExtraction
from tycho_launch.extract.schema import PublicationExtractionResult

EXTRACTION_VERSION = "1.0.0"

# Maximum characters of publication text sent to Claude.
# Full text can be very long; trim to keep costs reasonable while
# retaining all Results / Discussion content (typical papers fit in ~15k chars).
_MAX_TEXT_CHARS = 20_000

_SYSTEM_PROMPT = """\
You are a expert clinical trial analyst extracting structured data from scientific publications.
Your task is to populate the extract_trial_data tool with every piece of information you can find.

Guidelines:
- Extract data only from what is explicitly stated; do not infer or hallucinate values.
- For numeric results (HR, p-values, CIs), report exactly as stated.
- For the soc_displacement_evidence field, reason carefully about whether the data in this paper
  provides evidence that the investigational drug could displace the current standard of care in
  the studied indication and line of therapy. Consider magnitude of benefit, statistical
  significance, patient population relevance, and safety trade-offs.
- If data is missing or unclear, leave the field null rather than guessing.
- confidence_score: use 0.85-0.95 for full text with clear results; 0.45-0.60 for abstract only.
"""


def _build_user_prompt(title: str | None, text: str, completeness: str) -> str:
    header = f"PUBLICATION TITLE: {title or 'Unknown'}\nTEXT SOURCE: {completeness}\n\n"
    return header + text[:_MAX_TEXT_CHARS]


class PublicationExtractor:
    """Runs Claude extraction on a Publication and stores the result.

    Parameters
    ----------
    session:
        SQLAlchemy session for reading Publication rows and writing
        PublicationExtraction rows.
    anthropic_client:
        Optional pre-built anthropic.Anthropic client (injected in tests).
    """

    def __init__(
        self,
        session: Session,
        anthropic_client: Any | None = None,
    ) -> None:
        self.session = session
        self._anthropic_client = anthropic_client

    @property
    def _client(self) -> Any:
        if self._anthropic_client is None:
            try:
                import anthropic  # type: ignore[import]
            except ImportError as exc:
                raise RuntimeError(
                    "anthropic package not installed. Run: poetry add anthropic"
                ) from exc
            api_key = settings.anthropic_api_key
            if not api_key:
                raise RuntimeError(
                    "ANTHROPIC_API_KEY is not set. Add it to your .env file."
                )
            self._anthropic_client = anthropic.Anthropic(api_key=api_key)
        return self._anthropic_client

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def extract(self, publication_id: str) -> PublicationExtraction:
        """Run extraction on a single Publication row.

        Returns the PublicationExtraction record (created or updated).
        Raises RuntimeError if the publication is not found.
        """
        pub: Publication | None = self.session.get(Publication, publication_id)
        if pub is None:
            raise RuntimeError(f"Publication not found: {publication_id}")

        # Determine text source and content
        if pub.full_text and len(pub.full_text) > 200:
            text = pub.full_text
            completeness = "full_text"
        elif pub.abstract:
            text = pub.abstract
            completeness = "abstract_only"
        else:
            return self._store_failed_extraction(
                pub, "No text content available (no abstract or full text stored)"
            )

        try:
            result = self._call_claude(pub.title, text, completeness)
        except Exception as exc:
            return self._store_failed_extraction(pub, str(exc))

        return self._store_extraction(pub, result)

    def extract_by_pmid(self, pmid: str) -> PublicationExtraction:
        """Convenience method: look up by PMID and extract."""
        pub: Publication | None = (
            self.session.query(Publication).filter_by(pmid=pmid).first()
        )
        if pub is None:
            raise RuntimeError(f"Publication not found for PMID: {pmid}")
        return self.extract(pub.id)

    # ------------------------------------------------------------------
    # Claude interaction
    # ------------------------------------------------------------------

    def _call_claude(
        self, title: str | None, text: str, completeness: str
    ) -> PublicationExtractionResult:
        """Send text to Claude using tool use and parse the structured response."""
        tool_schema = _build_extraction_tool_schema()

        response = self._client.messages.create(
            model=settings.extraction_model,
            max_tokens=4096,
            system=_SYSTEM_PROMPT,
            tools=[tool_schema],
            tool_choice={"type": "tool", "name": "extract_trial_data"},
            messages=[
                {
                    "role": "user",
                    "content": _build_user_prompt(title, text, completeness),
                }
            ],
        )

        # Find the tool use block
        tool_input: dict[str, Any] = {}
        for block in response.content:
            if block.type == "tool_use" and block.name == "extract_trial_data":
                tool_input = block.input
                break

        if not tool_input:
            raise RuntimeError("Claude did not return a tool_use block")

        # Inject completeness (model doesn't need to determine this)
        tool_input["data_completeness"] = completeness
        tool_input.setdefault("extraction_version", EXTRACTION_VERSION)

        return PublicationExtractionResult.model_validate(tool_input)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _store_extraction(
        self, pub: Publication, result: PublicationExtractionResult
    ) -> PublicationExtraction:
        """Write or update a PublicationExtraction row for the given publication."""
        # Denormalize key fields
        molecule_names = [m.inn_name for m in result.molecules]
        indication_name: str | None = result.indication.disease if result.indication else None
        trial_phase: str | None = (
            result.trial_design.phase if result.trial_design else None
        )
        primary_endpoint_met: int | None = None
        if result.primary_endpoint and result.primary_endpoint.endpoint_met is not None:
            primary_endpoint_met = int(result.primary_endpoint.endpoint_met)
        has_results = int(result.primary_endpoint is not None)

        existing = (
            self.session.query(PublicationExtraction)
            .filter_by(publication_id=pub.id)
            .order_by(PublicationExtraction.extracted_at.desc())
            .first()
        )

        extracted_data = result.model_dump()

        if existing and existing.extraction_version == EXTRACTION_VERSION:
            # Update in place for same version
            existing.extracted_at = datetime.utcnow()
            existing.status = "success"
            existing.extracted_data = extracted_data
            existing.molecule_names = molecule_names
            existing.indication_name = indication_name
            existing.trial_phase = trial_phase
            existing.primary_endpoint_met = primary_endpoint_met
            existing.has_results = has_results
            existing.confidence_score = result.confidence_score
            existing.data_completeness = result.data_completeness
            existing.extraction_notes = result.extraction_notes
            existing.updated_at = datetime.utcnow()
            self.session.commit()
            return existing

        extraction = PublicationExtraction(
            publication_id=pub.id,
            extraction_model=settings.extraction_model,
            extraction_version=EXTRACTION_VERSION,
            extracted_at=datetime.utcnow(),
            status="success",
            extracted_data=extracted_data,
            molecule_names=molecule_names,
            indication_name=indication_name,
            trial_phase=trial_phase,
            primary_endpoint_met=primary_endpoint_met,
            has_results=has_results,
            confidence_score=result.confidence_score,
            data_completeness=result.data_completeness,
            extraction_notes=result.extraction_notes,
        )
        self.session.add(extraction)
        self.session.commit()
        return extraction

    def _store_failed_extraction(
        self, pub: Publication, reason: str
    ) -> PublicationExtraction:
        extraction = PublicationExtraction(
            publication_id=pub.id,
            extraction_model=settings.extraction_model,
            extraction_version=EXTRACTION_VERSION,
            extracted_at=datetime.utcnow(),
            status="failed",
            extracted_data=None,
            has_results=0,
            extraction_notes=reason,
        )
        self.session.add(extraction)
        self.session.commit()
        return extraction


# ---------------------------------------------------------------------------
# Tool schema (Claude tool use definition)
# ---------------------------------------------------------------------------

def _build_extraction_tool_schema() -> dict[str, Any]:
    """Build the Claude tool definition for structured extraction.

    The schema mirrors PublicationExtractionResult but expressed as a JSON
    Schema object for the Anthropic API.  Claude fills in this structure
    based on the publication text.
    """
    return {
        "name": "extract_trial_data",
        "description": (
            "Extract all available clinical trial information from the publication text. "
            "Populate every field you can find evidence for; leave fields null if not stated."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "confidence_score": {
                    "type": "number",
                    "description": (
                        "Your confidence in extraction quality (0-1). "
                        "Use 0.85-0.95 for full text with clear results; 0.45-0.60 for abstract only."
                    ),
                },
                "molecules": {
                    "type": "array",
                    "description": "All drugs/biologics/devices studied, including comparators",
                    "items": {
                        "type": "object",
                        "properties": {
                            "inn_name": {"type": "string"},
                            "brand_name": {"type": ["string", "null"]},
                            "synonyms": {"type": "array", "items": {"type": "string"}},
                            "drug_class": {"type": ["string", "null"]},
                            "target": {"type": ["string", "null"]},
                            "mechanism_of_action": {"type": ["string", "null"]},
                            "route_of_administration": {"type": ["string", "null"]},
                            "dose_and_schedule": {"type": ["string", "null"]},
                            "developer": {"type": ["string", "null"]},
                            "is_experimental": {
                                "type": "boolean",
                                "description": "True for investigational arm; False for comparator/SoC",
                            },
                        },
                        "required": ["inn_name"],
                    },
                },
                "trial_design": {
                    "type": ["object", "null"],
                    "properties": {
                        "nct_id": {"type": ["string", "null"]},
                        "trial_name": {"type": ["string", "null"]},
                        "study_type": {"type": ["string", "null"]},
                        "phase": {"type": ["string", "null"]},
                        "randomization": {"type": ["boolean", "null"]},
                        "blinding": {"type": ["string", "null"]},
                        "comparator": {"type": ["string", "null"]},
                        "arms": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "treatment": {"type": "string"},
                                    "n_enrolled": {"type": ["integer", "null"]},
                                    "n_analyzed": {"type": ["integer", "null"]},
                                },
                                "required": ["name", "treatment"],
                            },
                        },
                        "sample_size_total": {"type": ["integer", "null"]},
                        "enrollment_period": {"type": ["string", "null"]},
                        "follow_up_median_months": {"type": ["number", "null"]},
                        "geography": {"type": "array", "items": {"type": "string"}},
                    },
                },
                "indication": {
                    "type": ["object", "null"],
                    "properties": {
                        "disease": {"type": "string"},
                        "disease_subtype": {"type": ["string", "null"]},
                        "stage_or_severity": {"type": ["string", "null"]},
                        "biomarker_selection": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "line_of_therapy": {"type": ["string", "null"]},
                        "prior_treatments": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "patient_population_description": {"type": ["string", "null"]},
                        "icd_10_code": {"type": ["string", "null"]},
                    },
                    "required": ["disease"],
                },
                "primary_endpoint": {
                    "type": ["object", "null"],
                    "properties": {
                        "measure": {"type": "string"},
                        "endpoint_type": {"type": "string", "enum": ["primary", "secondary", "exploratory"]},
                        "time_frame": {"type": ["string", "null"]},
                        "result_experimental": {"type": ["string", "null"]},
                        "result_control": {"type": ["string", "null"]},
                        "effect_measure": {"type": ["string", "null"]},
                        "effect_value": {"type": ["number", "null"]},
                        "confidence_interval_95_lower": {"type": ["number", "null"]},
                        "confidence_interval_95_upper": {"type": ["number", "null"]},
                        "p_value": {"type": ["number", "null"]},
                        "statistical_significance": {"type": ["boolean", "null"]},
                        "endpoint_met": {"type": ["boolean", "null"]},
                        "clinical_significance": {"type": ["string", "null"]},
                    },
                    "required": ["measure", "endpoint_type"],
                },
                "secondary_endpoints": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "measure": {"type": "string"},
                            "endpoint_type": {
                                "type": "string",
                                "enum": ["primary", "secondary", "exploratory"],
                            },
                            "time_frame": {"type": ["string", "null"]},
                            "result_experimental": {"type": ["string", "null"]},
                            "result_control": {"type": ["string", "null"]},
                            "effect_measure": {"type": ["string", "null"]},
                            "effect_value": {"type": ["number", "null"]},
                            "confidence_interval_95_lower": {"type": ["number", "null"]},
                            "confidence_interval_95_upper": {"type": ["number", "null"]},
                            "p_value": {"type": ["number", "null"]},
                            "statistical_significance": {"type": ["boolean", "null"]},
                            "endpoint_met": {"type": ["boolean", "null"]},
                            "clinical_significance": {"type": ["string", "null"]},
                        },
                        "required": ["measure", "endpoint_type"],
                    },
                },
                "safety": {
                    "type": ["object", "null"],
                    "properties": {
                        "any_adverse_event_rate_experimental_pct": {"type": ["number", "null"]},
                        "grade_3_4_adverse_event_rate_experimental_pct": {
                            "type": ["number", "null"]
                        },
                        "any_adverse_event_rate_control_pct": {"type": ["number", "null"]},
                        "grade_3_4_adverse_event_rate_control_pct": {"type": ["number", "null"]},
                        "serious_adverse_event_rate_experimental_pct": {
                            "type": ["number", "null"]
                        },
                        "discontinuation_due_to_ae_experimental_pct": {
                            "type": ["number", "null"]
                        },
                        "treatment_related_deaths": {"type": ["integer", "null"]},
                        "notable_adverse_events": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                },
                "conclusions": {
                    "type": ["object", "null"],
                    "properties": {
                        "authors_conclusion": {"type": ["string", "null"]},
                        "primary_endpoint_met": {"type": ["boolean", "null"]},
                        "overall_benefit_risk_assessment": {"type": ["string", "null"]},
                        "standard_of_care_context": {"type": ["string", "null"]},
                        "regulatory_implications": {"type": ["string", "null"]},
                        "practice_changing_potential": {"type": ["string", "null"]},
                        "soc_displacement_evidence": {
                            "type": ["string", "null"],
                            "description": (
                                "Evidence from this paper that the investigational therapy could "
                                "displace current standard of care in this indication/line. "
                                "Include magnitude of benefit, relevance of patient population, "
                                "and safety considerations."
                            ),
                        },
                    },
                },
                "extraction_notes": {
                    "type": ["string", "null"],
                    "description": "Any caveats, ambiguities, or quality notes about this extraction",
                },
            },
            "required": ["confidence_score", "molecules"],
        },
    }

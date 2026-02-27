"""Pydantic schema for publication extraction results.

This module defines the structured output that Claude produces when analyzing
a clinical trial publication. Every field is optional so partial extraction
(e.g., from abstract-only text) is valid and clearly indicated.

Hierarchy
---------
PublicationExtractionResult
  ├── molecules: list[ExtractedMolecule]
  ├── trial_design: ExtractedTrialDesign | None
  ├── indication: ExtractedIndication | None
  ├── primary_endpoint: ExtractedEndpointResult | None
  ├── secondary_endpoints: list[ExtractedEndpointResult]
  ├── safety: ExtractedSafety | None
  └── conclusions: ExtractedConclusions | None
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ExtractedMolecule(BaseModel):
    """A drug, biologic, or device evaluated in the trial."""

    inn_name: str = Field(description="International Nonproprietary Name (INN) or generic name")
    brand_name: str | None = Field(default=None, description="Approved brand / trade name")
    synonyms: list[str] = Field(
        default_factory=list,
        description="Code names, aliases, other identifiers (e.g. MK-3475)",
    )
    drug_class: str | None = Field(
        default=None,
        description="Drug class (e.g. monoclonal antibody, small molecule, CAR-T, ADC)",
    )
    target: str | None = Field(
        default=None,
        description="Primary biological target (e.g. PD-1, VEGFR2, HER2)",
    )
    mechanism_of_action: str | None = Field(
        default=None,
        description="How the molecule exerts its effect (e.g. PD-1/PD-L1 checkpoint blockade)",
    )
    route_of_administration: str | None = Field(
        default=None,
        description="Intravenous, subcutaneous, oral, etc.",
    )
    dose_and_schedule: str | None = Field(
        default=None,
        description="Dose and regimen used in this trial (e.g. 200 mg Q3W IV)",
    )
    developer: str | None = Field(
        default=None,
        description="Company or institution developing the molecule",
    )
    is_experimental: bool = Field(
        default=True,
        description="True if this is the investigational agent; False if it is the comparator/SoC",
    )


class ExtractedArm(BaseModel):
    """A treatment arm within the trial."""

    name: str = Field(description="Arm label or identifier")
    treatment: str = Field(description="Treatment received in this arm")
    n_enrolled: int | None = Field(default=None, description="Number of patients enrolled")
    n_analyzed: int | None = Field(default=None, description="Number of patients in primary analysis")


class ExtractedTrialDesign(BaseModel):
    """Structural details of the clinical trial."""

    nct_id: str | None = Field(default=None, description="ClinicalTrials.gov NCT identifier")
    trial_name: str | None = Field(
        default=None,
        description="Named trial identifier (e.g. KEYNOTE-522, MONARCH-3)",
    )
    study_type: str | None = Field(
        default=None,
        description="RCT, single-arm, cohort, open-label extension, etc.",
    )
    phase: str | None = Field(
        default=None,
        description="Trial phase: Phase 1, Phase 2, Phase 3, Phase 1/2, etc.",
    )
    randomization: bool | None = Field(
        default=None,
        description="True if participants were randomized",
    )
    blinding: str | None = Field(
        default=None,
        description="Open-label, single-blind, or double-blind",
    )
    comparator: str | None = Field(
        default=None,
        description="Control arm treatment (e.g. placebo, standard chemotherapy)",
    )
    arms: list[ExtractedArm] = Field(default_factory=list)
    sample_size_total: int | None = Field(
        default=None, description="Total planned or enrolled sample size"
    )
    enrollment_period: str | None = Field(
        default=None, description="Dates or description of enrollment window"
    )
    follow_up_median_months: float | None = Field(
        default=None, description="Median follow-up duration in months at time of analysis"
    )
    geography: list[str] = Field(
        default_factory=list,
        description="Countries or regions where the trial was conducted",
    )


class ExtractedIndication(BaseModel):
    """The disease target and patient population."""

    disease: str = Field(description="Primary disease name (e.g. non-small cell lung cancer)")
    disease_subtype: str | None = Field(
        default=None,
        description="Histological or molecular subtype (e.g. squamous, adenocarcinoma)",
    )
    stage_or_severity: str | None = Field(
        default=None,
        description="Disease stage or severity (e.g. Stage IV, moderate-to-severe)",
    )
    biomarker_selection: list[str] = Field(
        default_factory=list,
        description=(
            "Biomarker criteria for patient selection "
            "(e.g. PD-L1 TPS >= 1%, EGFR wild-type, MSI-H)"
        ),
    )
    line_of_therapy: str | None = Field(
        default=None,
        description="Treatment line (e.g. first-line, second-line, maintenance)",
    )
    prior_treatments: list[str] = Field(
        default_factory=list,
        description="Required or allowed prior treatments",
    )
    patient_population_description: str | None = Field(
        default=None,
        description="Free-text summary of the enrolled patient population",
    )
    icd_10_code: str | None = Field(
        default=None, description="ICD-10 code for the primary disease"
    )


class ExtractedEndpointResult(BaseModel):
    """An endpoint (primary or secondary) with its reported result."""

    measure: str = Field(description="Endpoint measure (e.g. overall survival, PFS, ORR)")
    endpoint_type: str = Field(
        description="primary, secondary, or exploratory"
    )
    time_frame: str | None = Field(
        default=None, description="Assessment time frame (e.g. at 12 months, from randomization)"
    )
    # Quantitative results
    result_experimental: str | None = Field(
        default=None,
        description="Result in the experimental arm (e.g. median OS 20.2 months, ORR 45%)",
    )
    result_control: str | None = Field(
        default=None,
        description="Result in the control arm (e.g. median OS 14.2 months, ORR 28%)",
    )
    # Effect measures
    effect_measure: str | None = Field(
        default=None,
        description="Statistical effect measure type (HR, OR, RR, MD, difference, etc.)",
    )
    effect_value: float | None = Field(
        default=None, description="Numeric effect estimate (e.g. HR = 0.73)"
    )
    confidence_interval_95_lower: float | None = Field(
        default=None, description="Lower bound of 95% CI"
    )
    confidence_interval_95_upper: float | None = Field(
        default=None, description="Upper bound of 95% CI"
    )
    p_value: float | None = Field(default=None, description="Reported p-value")
    statistical_significance: bool | None = Field(
        default=None,
        description="True if result crossed the pre-specified significance threshold",
    )
    endpoint_met: bool | None = Field(
        default=None,
        description="True if the pre-specified endpoint criterion was met",
    )
    clinical_significance: str | None = Field(
        default=None,
        description="Assessment of clinical meaningfulness of the result",
    )


class ExtractedSafety(BaseModel):
    """Safety and tolerability data from the publication."""

    any_adverse_event_rate_experimental_pct: float | None = Field(
        default=None, description="% patients with any AE in experimental arm"
    )
    grade_3_4_adverse_event_rate_experimental_pct: float | None = Field(
        default=None, description="% patients with Grade 3-4 AE in experimental arm"
    )
    any_adverse_event_rate_control_pct: float | None = Field(
        default=None, description="% patients with any AE in control arm"
    )
    grade_3_4_adverse_event_rate_control_pct: float | None = Field(
        default=None, description="% patients with Grade 3-4 AE in control arm"
    )
    serious_adverse_event_rate_experimental_pct: float | None = Field(
        default=None, description="% serious AEs in experimental arm"
    )
    discontinuation_due_to_ae_experimental_pct: float | None = Field(
        default=None, description="% discontinuations due to AE in experimental arm"
    )
    treatment_related_deaths: int | None = Field(
        default=None, description="Number of treatment-related deaths"
    )
    notable_adverse_events: list[str] = Field(
        default_factory=list,
        description="Most clinically notable or drug-class-specific adverse events",
    )


class ExtractedConclusions(BaseModel):
    """Authors' conclusions and clinical context."""

    authors_conclusion: str | None = Field(
        default=None,
        description="Verbatim or close paraphrase of the authors' primary conclusion",
    )
    primary_endpoint_met: bool | None = Field(
        default=None, description="Whether the primary endpoint was met"
    )
    overall_benefit_risk_assessment: str | None = Field(
        default=None,
        description="Authors' benefit-risk assessment: positive, negative, or uncertain",
    )
    standard_of_care_context: str | None = Field(
        default=None,
        description=(
            "How the authors position results against current standard of care — "
            "does this treatment improve on, match, or fall short of existing SoC?"
        ),
    )
    regulatory_implications: str | None = Field(
        default=None,
        description="Any discussion of regulatory pathway, approval, or submission",
    )
    practice_changing_potential: str | None = Field(
        default=None,
        description=(
            "Authors' or reviewers' assessment of whether results could change clinical practice"
        ),
    )
    soc_displacement_evidence: str | None = Field(
        default=None,
        description=(
            "Evidence from this publication that the investigational therapy could displace "
            "or replace current standard of care in the studied indication and line of therapy. "
            "Include specific comparisons, magnitude of benefit, and any caveats."
        ),
    )


class PublicationExtractionResult(BaseModel):
    """Top-level container for all structured data extracted from a publication.

    Produced by the Claude extraction pipeline and stored in
    PublicationExtraction.extracted_data (JSON column).
    """

    extraction_version: str = Field(default="1.0.0")
    data_completeness: str = Field(
        description="full_text if body text was available; abstract_only if only abstract was used"
    )
    confidence_score: float = Field(
        ge=0.0,
        le=1.0,
        description=(
            "Estimated extraction confidence: 0.9 for full text with clear results, "
            "0.5 for abstract-only, lower if results are ambiguous or missing"
        ),
    )
    molecules: list[ExtractedMolecule] = Field(default_factory=list)
    trial_design: ExtractedTrialDesign | None = Field(default=None)
    indication: ExtractedIndication | None = Field(default=None)
    primary_endpoint: ExtractedEndpointResult | None = Field(default=None)
    secondary_endpoints: list[ExtractedEndpointResult] = Field(default_factory=list)
    safety: ExtractedSafety | None = Field(default=None)
    conclusions: ExtractedConclusions | None = Field(default=None)
    extraction_notes: str | None = Field(
        default=None,
        description="Any caveats, ambiguities, or quality notes about this extraction",
    )

# Tycho Launch – Stage 1 Ontology Specification

## Overview

This document defines the core entity model for the Agentic Drug Launch Platform.
Stage 1 focuses on **Market Analytics** ingested from public clinical data sources.

---

## Entities

### 1. TherapeuticArea
Top-level clinical classification (e.g., Oncology, Immunology, Neurology).

| Field              | Type       | Description                                 |
|--------------------|------------|---------------------------------------------|
| id                 | UUID (PK)  | Unique identifier                           |
| name               | string     | Canonical name (unique)                     |
| description        | text       | Optional free-text description              |
| source_document_id | UUID (FK)  | Provenance: source that introduced this TA  |
| created_at         | datetime   | Record creation timestamp (UTC)             |
| updated_at         | datetime   | Last update timestamp (UTC)                 |

**Relationships:**
- One TherapeuticArea → many Indications

---

### 2. Indication
A clinical indication within a therapeutic area (e.g., Plaque Psoriasis under Dermatology).

| Field              | Type       | Description                                     |
|--------------------|------------|-------------------------------------------------|
| id                 | UUID (PK)  | Unique identifier                               |
| name               | string     | Canonical name                                  |
| therapeutic_area_id| UUID (FK)  | Parent therapeutic area                         |
| description        | text       | Optional description                            |
| source_document_id | UUID (FK)  | Provenance                                      |
| created_at         | datetime   |                                                 |
| updated_at         | datetime   |                                                 |

**Relationships:**
- Many Indications → one TherapeuticArea
- One Indication → many Diseases

---

### 3. Disease
A specific disease or condition (may map to ICD codes).

| Field              | Type       | Description               |
|--------------------|------------|---------------------------|
| id                 | UUID (PK)  |                           |
| name               | string     | Canonical disease name    |
| indication_id      | UUID (FK)  | Parent indication         |
| icd_code           | string     | ICD-10/11 code (optional) |
| description        | text       |                           |
| source_document_id | UUID (FK)  | Provenance                |
| created_at         | datetime   |                           |
| updated_at         | datetime   |                           |

---

### 4. Company
A pharmaceutical / biotech / medtech organization.

| Field              | Type       | Description                        |
|--------------------|------------|------------------------------------|
| id                 | UUID (PK)  |                                    |
| name               | string     | Legal or trade name (unique)       |
| hq_country         | string     | Headquarters country (ISO alpha-2) |
| source_document_id | UUID (FK)  | Provenance                         |
| created_at         | datetime   |                                    |
| updated_at         | datetime   |                                    |

**Relationships:**
- One Company → many Assets

---

### 5. MechanismOfAction
The biological mechanism by which an asset exerts its effect (e.g., TNF inhibitor, PD-1 checkpoint).

| Field              | Type       | Description           |
|--------------------|------------|-----------------------|
| id                 | UUID (PK)  |                       |
| name               | string     | Canonical MoA name    |
| description        | text       |                       |
| source_document_id | UUID (FK)  | Provenance            |
| created_at         | datetime   |                       |
| updated_at         | datetime   |                       |

---

### 6. Asset
A drug, biologic, or device in development or on market.

| Field                  | Type       | Description                         |
|------------------------|------------|-------------------------------------|
| id                     | UUID (PK)  |                                     |
| name                   | string     | INN or brand name                   |
| company_id             | UUID (FK)  | Developing / marketing company      |
| mechanism_of_action_id | UUID (FK)  | Associated MoA                      |
| description            | text       |                                     |
| source_document_id     | UUID (FK)  | Provenance                          |
| created_at             | datetime   |                                     |
| updated_at             | datetime   |                                     |

**Relationships:**
- Many Assets → one Company
- Many Assets → one MechanismOfAction
- Derived from ClinicalTrial.interventions (Stage 1 heuristic)

---

### 7. ClinicalTrial
A registered clinical study (primary source: ClinicalTrials.gov).

| Field              | Type         | Description                                   |
|--------------------|--------------|-----------------------------------------------|
| id                 | UUID (PK)    |                                               |
| nct_id             | string (UQ)  | ClinicalTrials.gov NCT identifier             |
| title              | text         | Brief title                                   |
| status             | string       | Overall status (e.g., COMPLETED, RECRUITING)  |
| phase              | string       | Trial phase(s), comma-separated               |
| conditions         | JSON array   | Disease/condition names                       |
| interventions      | JSON array   | Intervention names (drug names)               |
| sponsor            | string       | Lead sponsor name                             |
| start_date         | string       | Start date (YYYY-MM or YYYY-MM-DD)            |
| completion_date    | string       | Primary completion date                       |
| source_document_id | UUID (FK)    | Raw payload provenance                        |
| ingestion_run_id   | UUID (FK)    | Which pipeline run created this               |
| created_at         | datetime     |                                               |
| updated_at         | datetime     |                                               |

**Relationships:**
- One ClinicalTrial → many Endpoints
- Many ClinicalTrials → one SourceDocument
- Many ClinicalTrials → one IngestionRun

---

### 8. Endpoint
A primary or secondary outcome measure for a clinical trial.

| Field             | Type      | Description                        |
|-------------------|-----------|------------------------------------|
| id                | UUID (PK) |                                    |
| clinical_trial_id | UUID (FK) | Parent trial                       |
| endpoint_type     | string    | "primary" or "secondary"           |
| measure           | text      | Outcome measure description        |
| time_frame        | string    | Assessment time frame              |
| description       | text      | Additional description             |
| created_at        | datetime  |                                    |
| updated_at        | datetime  |                                    |

---

### 9. SourceDocument
Raw payload captured from an external data source; provides full provenance.

| Field        | Type      | Description                                   |
|--------------|-----------|-----------------------------------------------|
| id           | UUID (PK) |                                               |
| source_name  | string    | Identifier of the source (e.g., "clinicaltrials_gov") |
| source_url   | text      | URL from which the payload was fetched        |
| retrieved_at | datetime  | When the payload was captured                 |
| raw_json     | JSON      | Full raw API response                         |
| created_at   | datetime  |                                               |
| updated_at   | datetime  |                                               |

**Design principle:** Every entity row that originates from an external source
must carry a `source_document_id` FK, ensuring full audit trail.

---

### 10. IngestionRun
Tracks execution metadata for a pipeline run.

| Field          | Type      | Description                        |
|----------------|-----------|------------------------------------|
| id             | UUID (PK) |                                    |
| source_name    | string    | Pipeline identifier                |
| status         | string    | "running" / "completed" / "failed" |
| started_at     | datetime  |                                    |
| completed_at   | datetime  |                                    |
| number_fetched | int       | Records fetched from source        |
| number_created | int       | New DB rows inserted               |
| number_updated | int       | Existing rows updated              |
| errors_count   | int       | Errors encountered                 |
| created_at     | datetime  |                                    |

---

### 11. EntityAlias
Minimal entity resolution: links an alias string to a canonical entity.

| Field            | Type      | Description                                         |
|------------------|-----------|-----------------------------------------------------|
| id               | UUID (PK) |                                                     |
| entity_type      | string    | e.g., "Asset", "Company", "Disease"                 |
| entity_id        | UUID      | FK to the canonical entity (string, not typed FK)   |
| alias            | string    | The alias or synonym string                         |
| source           | string    | Where this alias came from                          |
| confidence_score | float     | 0–1 confidence that alias maps to entity            |
| created_at       | datetime  |                                                     |

---

## Provenance & Confidence

### Source Provenance
- Every entity row carries `source_document_id` referencing the raw payload.
- `IngestionRun` tracks when, what, and how many records were processed.
- `SourceDocument.raw_json` stores the verbatim API response for replay / audit.

### Confidence Scoring (Stage 1 Heuristic)
Confidence is expressed as a `float` in `[0, 1]`.

**Asset Market Intelligence Report confidence formula:**
```
base_score = 0.2
+ 0.1 if linked_trials >= 5
+ 0.1 if endpoints_count > 0
= max score: 0.4  (Stage 1 data only, capped at 0.5)
```

**Stage 1 completeness gaps (always surfaced in reports):**
- CMS / claims-level prescription volume data: _missing_
- FDA approval / label data: _missing_
- Epidemiology / patient population estimates: _missing_
- Pricing & reimbursement data: _missing_
- Competitor launch event timelines: _missing_

---

## Relationships Diagram (text)

```
TherapeuticArea
    └── Indication
            └── Disease

Company ──────────────────────────────────────── Asset
MechanismOfAction ───────────────────────────────┘

ClinicalTrial ──► SourceDocument
    └── Endpoint  └── (raw payload)
    └── IngestionRun

EntityAlias ──► (any entity by entity_type + entity_id)
```

---

## Stage 1 Limitations

1. Assets are derived heuristically from `ClinicalTrial.interventions` text,
   not from a curated asset registry.
2. TherapeuticArea / Indication / Disease hierarchy is not auto-populated;
   fields exist in schema for future enrichment.
3. EntityAlias table exists but resolution logic is minimal.
4. Confidence scores are rule-based, not ML-derived.
5. Only ClinicalTrials.gov is ingested; no proprietary data.

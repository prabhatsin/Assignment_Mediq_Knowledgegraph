# Evaluation round 3 — first-run held-out results (v3 hybrid)

Frozen code: tag `retrieval-frozen-v3`. 25 condition questions on topics not used before (15 direct, 5 confusable, 2 symptom-only, 3 not covered; **11 use everyday words** instead of the guideline's term, e.g. 'white patches on the skin' for vitiligo) plus 5 drug questions. Every expected quote was verified verbatim on its PDF page. Run once on the hybrid and the vector-only baseline; **first-run numbers, nothing tuned afterwards.**

## Why v3 exists: development comparison before the freeze

All earlier questions (70: the original 15 and rounds 1 and 2) became development data. Three versions on the same questions (`eval/dev_compare_v3.json`):

| metric | vector-only | v2.1 (graph-first) | v3 hybrid |
|---|---|---|---|
| guideline hit@1 | 93.1% | 89.7% | 93.1% |
| guideline hit@3 | 98.3% | 89.7% | 100.0% |
| answer-or-refuse accuracy | 98.5% | 92.3% | 98.5% |
| citation validity | 100.0% | 100.0% | 100.0% |
| number accuracy | 100.0% | 100.0% | 100.0% |
| drug recall of expected pages | 40.3% | 67.7% | 71.0% |

Graph steps checked one at a time on ranking (`eval/rank_compare.py`): fusing the graph ranking raised hit@3 from 98.3% to 100%; the adult/child and similar-condition adjustments changed no development ranking (kept, as they did no harm). The first hybrid refused D7 where the baseline answered, so before refusing it now also tries the baseline's own evidence.

## Held-out results: condition questions

| metric | v3 hybrid | vector-only |
|---|---|---|
| guideline hit@1 | 86.4% | 86.4% |
| guideline hit@3 | 100.0% | 100.0% |
| cited the expected page | 90.9% | 90.9% |
| citation validity | 100.0% | 100.0% |
| number accuracy | 100.0% | 100.0% |
| answer-or-refuse accuracy | 92.0% | 92.0% |
| median latency (s) | 7.33 | 4.02 |

## Held-out results: drug questions (reported separately)

| metric | v3 hybrid | vector-only |
|---|---|---|
| precision (cited page mentions the drug) | 94.5% | 96.9% |
| recall of expected pages | 52.2% | 33.3% |
| citation validity | 100.0% | 100.0% |
| answered | 4 | 5 |
| median latency s | 2.85 | 5.92 |

## Reading the results

- On condition questions the hybrid **tied** the baseline on every accuracy measure (both 86.4% hit@1, 100% hit@3, 92% answer-or-refuse, 100% citation and number accuracy). It was slower (7.3 s vs 4.0 s median): question parsing, graph linking and a larger evidence set add time.
- Both missed the same questions: P02 ('thinning hair on the crown') and P09 ('low sugar in a newborn') were refused because the retrieved evidence did not answer; P21 (symptom-only, a child with fever, drowsiness and a fit) ranked 'Fever in children' above 'Acute encephalitis syndrome'.
- On drug questions the graph templates found more of the expected pages (52.2% vs 33.3%) at slightly lower precision (94.5% vs 96.9%). Where the baseline wins: Q5 asked about *beta blockers*, a drug class; the template links only individual drug nodes, found none and refused, while vector search found the right page.

## Per question

| id | kind | everyday words | question | expected | v3 hybrid | vector-only |
|---|---|---|---|---|---|---|
| P01 | direct | yes (vitiligo) | What light treatments are used for white patches on the skin that keep spreading? | stw-v3-dermatology-vitiligo p1 | ✓ stw-v3-dermatology-vitiligo | ✓ stw-v3-dermatology-vitiligo |
| P02 | direct | yes (androgenetic alopecia) | What lotion is used for thinning hair on the crown of the head? | stw-v3-dermatology-alopecia p1 | refused ✗ | refused ✗ |
| P03 | direct | yes (gross haematuria) | How is heavy blood in the urine with clots managed? | stw-v1-urology-gross-hematuria p1 | ✓ stw-v1-urology-gross-hematuria | ✓ stw-v1-urology-gross-hematuria |
| P04 | direct | yes (female infertility) | After how long of trying without success is a woman under 35 considered unable to conceive? | stw-v3-infertility-female-infertility p1 | ✓ stw-v3-infertility-female-infertility | ✓ stw-v3-infertility-female-infertility |
| P05 | direct | yes (massive haemoptysis) | When is surgery needed for a patient coughing up a lot of blood? | stw-v4-interventional-radiology-image-guided-management-of-haemoptysis p1 | ✓ stw-v4-interventional-radiology-image-guided-management-of-haemoptysis | ✓ stw-v4-interventional-radiology-image-guided-management-of-haemoptysis |
| P06 | direct | yes (impetigo / bacterial skin infection) | Which creams are used for crusted, infected skin sores in children? | stw-v3-dermatology-bacterial-skin-infections p1 | ✓ stw-v3-dermatology-bacterial-skin-infections | ✓ stw-v3-dermatology-bacterial-skin-infections |
| P07 | direct | yes (deep neck space infection) | Which antibiotics are preferred for a pus collection deep in the neck? | stw-v1-ent-neck-space-infection p1 | ✓ stw-v1-ent-neck-space-infection | ✓ stw-v1-ent-neck-space-infection |
| P08 | direct | yes (septic arthritis) | For how long are antibiotics given for an infected joint? | stw-v3-orthopaedics-septic-arthritis p1 | ✓ stw-v3-orthopaedics-septic-arthritis | ✓ stw-v3-orthopaedics-septic-arthritis |
| P09 | direct | yes (neonatal hypoglycaemia) | Below what blood sugar level is low sugar in a newborn treated urgently and referred? | stw-v3-neonatology-neonatal-hypoglycemia p1 | refused ✗ | refused ✗ |
| P10 | direct |  | What fluids are given in the first hour for diabetic ketoacidosis? | stw-v3-endocrinology-diabetic-ketoacidosis p1 | ✓ stw-v3-endocrinology-diabetic-ketoacidosis | ✓ stw-v3-endocrinology-diabetic-ketoacidosis |
| P11 | direct |  | Which drugs should be ruled out as a cause of symptomatic bradycardia? | stw-v1-cardiology-bradyarrythmias p1 | ✓ stw-v1-cardiology-bradyarrythmias | ✓ stw-v1-cardiology-bradyarrythmias |
| P12 | direct |  | Who should be referred for low dose isotretinoin in rosacea? | stw-v3-dermatology-acne-roseacea p1 | ✓ stw-v3-dermatology-acne-roseacea | ✓ stw-v3-dermatology-acne-roseacea |
| P13 | direct |  | What are the aims of eczema management? | stw-v3-dermatology-eczema-dermatitis p1 | ✓ stw-v3-dermatology-eczema-dermatitis | ✓ stw-v3-dermatology-eczema-dermatitis |
| P14 | direct |  | Which pleural fluid tests are sent in suspected pleural tuberculosis? | stw-v2-adult-extrapulmonary-tuberculo-adult-pleural-tuberculosis p1 | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-pleural-tuberculosis | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-pleural-tuberculosis |
| P15 | direct |  | What is started for haemolytic jaundice before referral to a haematologist? | stw-v3-gastroenterology-jaundice p1 | ✓ stw-v3-gastroenterology-jaundice | ✓ stw-v3-gastroenterology-jaundice |
| P16 | confusable: intertrochanteric vs neck of femur fracture |  | What implant is used to fix an intertrochanteric fracture of the femur? | stw-v4-orthopaedics-intertrochanteric-femoral-fractures p1 | ✓ stw-v4-orthopaedics-intertrochanteric-femoral-fractures | ✓ stw-v4-orthopaedics-intertrochanteric-femoral-fractures |
| P17 | confusable: lower vs upper GI bleed |  | How is active lower gastrointestinal bleeding managed after stabilisation? | stw-v3-gastroenterology-gastrointestinal-bleed-part-b p1 | ✓ stw-v3-gastroenterology-gastrointestinal-bleed-part-b | ✓ stw-v3-gastroenterology-gastrointestinal-bleed-part-b |
| P18 | confusable: child SVT vs adult arrhythmia |  | What synchronized cardioversion energy is used for SVT in a child? | stw-v4-pediatric-cardiology-tachyarrhythmias p1 | ✓ stw-v4-pediatric-cardiology-tachyarrhythmias | ✓ stw-v4-pediatric-cardiology-tachyarrhythmias |
| P19 | confusable: adult vs child abdominal TB |  | In an adult with suspected abdominal tuberculosis, which ascitic fluid finding supports the diagnosis? | stw-v2-adult-extrapulmonary-tuberculo-adult-abdominal-tuberculosis p1 | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-abdominal-tuberculosis | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-abdominal-tuberculosis |
| P20 | confusable: pericardial vs pleural TB |  | Which investigations are desirable in suspected pericardial tuberculosis? | stw-v2-adult-extrapulmonary-tuberculo-adult-pericardial-tuberculosis p1 | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-pericardial-tuberculosis | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-pericardial-tuberculosis |
| P21 | symptom-only | yes (acute encephalitis syndrome) | A child has had fever for four days and is now drowsy and has had a fit. What should be done? | stw-v1-paediatrics-acute-encephalitis-syndrome-aes p1 | ✗ stw-v1-paediatrics-fever-in-children | ✗ stw-v1-paediatrics-fever-in-children |
| P22 | symptom-only | yes (jaundice) | An adult's eyes have turned yellow, the urine is dark and the stools are pale. What should be done? | stw-v3-gastroenterology-jaundice p1 | ✓ stw-v3-gastroenterology-jaundice | ✓ stw-v3-gastroenterology-jaundice |
| P23 | not covered |  | What is the treatment for cystic fibrosis lung infections? | not covered | refused ✓ | refused ✓ |
| P24 | not covered |  | Which medicine prevents motion sickness on a long bus journey? | not covered | refused ✓ | refused ✓ |
| P25 | not covered |  | How should head lice be treated in a school child? | not covered | refused ✓ | refused ✓ |
| Q1 | drug | | Which conditions is amoxicillin recommended for? | 28 pages | prec 19/22, recall 16/28 | prec 8/9, recall 8/28 |
| Q2 | drug | | For which infections is vancomycin recommended? | 26 pages | prec 10/10, recall 8/26 | prec 9/9, recall 7/26 |
| Q3 | drug | | In which conditions is prednisolone recommended? | 11 pages | prec 19/19, recall 11/11 | prec 8/8, recall 6/11 |
| Q4 | drug | | When is metformin contraindicated or to be avoided? | 2 pages | prec 4/4, recall 1/2 | prec 4/4, recall 1/2 |
| Q5 | drug | | When should beta blockers be avoided or are they contraindicated? | 2 pages | prec 0/0, recall 0/2 | prec 2/2, recall 1/2 |

# Evaluation round 2 — first-run held-out results

Frozen code: tag `retrieval-frozen-v2.1` (`retrieval-frozen-v2` plus a thread-safety fix for creating the Gemini client; the first attempt at this run crashed on question 1 before producing any result). 25 new condition questions plus 5 cross-guideline drug questions, all written from the PDFs on topics not used before; every expected quote was verified verbatim on its page. Run once; **these are the first-run numbers and nothing was tuned afterwards.**

## Condition questions (15 direct, 5 confusable, 2 symptom-only, 3 not covered)

| metric | system (graph) | vector-only |
|---|---|---|
| guideline hit@1 | 77.3% | 95.5% |
| guideline hit@3 | 77.3% | 100.0% |
| cited the expected page | 77.3% | 100.0% |
| citation validity | 100.0% | 100.0% |
| number accuracy | 100.0% | 100.0% |
| abstention accuracy | 80.0% | 100.0% |
| median latency (s) | 5.88 | 3.09 |

Citations checked: 18 vs 30; numbers checked against the raw PDF text: 48 vs 72.

## Cross-guideline drug questions (reported separately)

Expected pages were derived mechanically from the PDFs: extracted clinical pages where the drug name is followed by a dose within 40 characters (or, for contraindications, an 'avoid / contraindicated ... drug' sentence).

| metric | system (graph template) | vector-only |
|---|---|---|
| precision (cited page mentions the drug) | 100.0% | 100.0% |
| recall of expected pages | 67.7% | 40.3% |
| citation validity | 100.0% | 100.0% |
| median latency s | 2.44 | 3.89 |

Cited pages: system 52, baseline 28.

## Where the baseline wins, and why

The vector-only baseline won clearly on condition questions. The system abstained on answerable questions because its condition linking only accepts a condition whose words match (or a proven abbreviation); it has no knowledge of lay synonyms:

- N08 'chickenpox' vs the STW's 'varicella'; N04 'alcohol withdrawal' vs 'alcohol use disorder'; N09 'acute upper gastrointestinal bleeding' vs 'gastrointestinal bleed' (the broader-condition rule compared 'bleed' and 'bleeding' as different words); N05 'fungal nail infection' only reached a mention-level condition, which rule 4 blocks.
- N21 (symptom-only migraine): the right guideline was chosen but the evidence was judged not to answer.
- N13: the expected guideline was ranked first but the answer cited the antimicrobial guideline's page.

The same strictness is what keeps wrong merges and wrong answers out (all 3 not-covered questions abstained, 100% citation and number accuracy), but on this set it cost more than it saved. The graph wins where structure matters: drug questions across guidelines (recall 67.7% vs 40.3%) and, in round 1, guideline choice on two questions the baseline missed.

## Per question

| id | kind | question | expected | system | baseline |
|---|---|---|---|---|---|
| N01 | direct | How is acute severe hyponatraemia corrected? | stw-v3-endocrinology-hyponatremia p1 | ✓ stw-v3-endocrinology-hyponatremia | ✓ stw-v3-endocrinology-hyponatremia |
| N02 | direct | What blood pressure target is advised for adults with hypertension who also have diabetes or established cardiovascular disease? | stw-v1-cardiology-hypertension-in-adults p1 | ✓ stw-v1-cardiology-hypertension-in-adults | ✓ stw-v1-cardiology-hypertension-in-adults |
| N03 | direct | Which anticoagulants are preferred in atrial fibrillation? | stw-v1-cardiology-atrial-fibrillation p1 | ✓ stw-v1-cardiology-atrial-fibrillation | ✓ stw-v1-cardiology-atrial-fibrillation |
| N04 | direct | Which vitamin is given during alcohol withdrawal management and at what dose? | stw-v1-psychiatry-alcohol-use-disorder p1 | abstained ✗ | ✓ stw-v1-psychiatry-alcohol-use-disorder |
| N05 | direct | What is the terbinafine regimen for fungal nail infection? | stw-v3-dermatology-dermatophytosis p1 | abstained ✗ | ✓ stw-v3-dermatology-dermatophytosis |
| N06 | direct | How often should people with diabetes be screened for diabetic retinopathy? | stw-v3-ophthalmology-diabetic-retinopathy p1 | ✓ stw-v3-ophthalmology-diabetic-retinopathy | ✓ stw-v3-ophthalmology-diabetic-retinopathy |
| N07 | direct | How soon after injury should antibiotics be given for an open fracture? | stw-v4-orthopaedics-open-fractures p1 | ✓ stw-v4-orthopaedics-open-fractures | ✓ stw-v4-orthopaedics-open-fractures |
| N08 | direct | What is the oral acyclovir dose for chickenpox in adults? | stw-v3-dermatology-varicella-and-herpes p1 | abstained ✗ | ✓ stw-v3-dermatology-varicella-and-herpes |
| N09 | direct | What proton pump inhibitor regimen is given in acute upper gastrointestinal bleeding? | stw-v3-gastroenterology-gastrointestinal-bleed-part-a p1 | abstained ✗ | ✓ stw-v3-gastroenterology-gastrointestinal-bleed-part-a |
| N10 | direct | What is the starting dose of donepezil in dementia? | stw-v1-neurology-dementia p1 | ✓ stw-v1-neurology-dementia | ✓ stw-v1-neurology-dementia |
| N11 | direct | Which IV antibiotics are given for severe pneumonia in children aged 2 to 59 months? | stw-v1-paediatrics-severe-pneumonia p1 | ✓ stw-v1-paediatrics-severe-pneumonia | ✓ stw-v1-paediatrics-severe-pneumonia |
| N12 | direct | When should IVIG be started in Kawasaki disease? | stw-v4-pediatric-cardiology-kawasaki-disease p1 | ✓ stw-v4-pediatric-cardiology-kawasaki-disease | ✓ stw-v4-pediatric-cardiology-kawasaki-disease |
| N13 | direct | What is the dose of benzathine penicillin for secondary prophylaxis of rheumatic fever? | stw-v4-pediatric-cardiology-acute-rheumatic-fever p2 | ✓ stw-v4-pediatric-cardiology-acute-rheumatic-fever | ✗ gl-national-treatment-guidelines-antimicrobial-use-2025 |
| N14 | direct | How much ORS should a child under 2 years get after each loose stool? | stw-v1-paediatrics-diarrhea p1 | ✓ stw-v1-paediatrics-diarrhea | ✓ stw-v1-paediatrics-diarrhea |
| N15 | direct | Which drug is used first to control neonatal seizures? | stw-v3-neonatology-neonatal-seizures p1 | ✓ stw-v3-neonatology-neonatal-seizures | ✓ stw-v3-neonatology-neonatal-seizures |
| N16 | confusable: acute vs chronic rhinosinusitis | After how many weeks of symptoms is rhinosinusitis considered chronic? | stw-v1-ent-chronic-rhinosinusitis p1 | ✓ stw-v1-ent-chronic-rhinosinusitis | ✓ stw-v1-ent-chronic-rhinosinusitis |
| N17 | confusable: chronic vs acute limb ischaemia | What blood pressure and HbA1c targets are advised in chronic lower limb ischaemia? | stw-v4-cardiothoracic-and-vascular-su-chronic-lower-limb-ischemia-clli p1 | ✓ stw-v4-cardiothoracic-and-vascular-su-chronic-lower-limb-ischemia-clli | ✓ stw-v4-cardiothoracic-and-vascular-su-chronic-lower-limb-ischemia-clli |
| N18 | confusable: child vs adult lymph node TB | In a child, what lymph node size suggests lymph node tuberculosis? | stw-v2-paediatric-tuberculosis-paediatric-lymph-node-tuberculosis p1 | ✓ stw-v2-paediatric-tuberculosis-paediatric-lymph-node-tuberculosis | ✓ stw-v2-paediatric-tuberculosis-paediatric-lymph-node-tuberculosis |
| N19 | confusable: adult vs child lymph node TB | In adults, what size of lymph node enlargement should prompt evaluation for lymph node tuberculosis? | stw-v2-adult-extrapulmonary-tuberculo-adult-lymph-node-tuberculosis p1 | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-lymph-node-tuberculosis | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-lymph-node-tuberculosis |
| N20 | confusable: haemodialysis vs peritoneal dialysis | Which vascular access is preferred for haemodialysis? | stw-v1-nephrology-hemodialysis p1 | ✓ stw-v1-nephrology-hemodialysis | ✓ stw-v1-nephrology-hemodialysis |
| N21 | symptom-only | A patient has recurrent headaches with visual aura, sensitivity to light and sound and nausea, relieved by sleep. What should be done? | stw-v1-neurology-headache p1 | abstained ✗ | ✓ stw-v1-neurology-headache |
| N22 | symptom-only | An elderly man cannot pass urine and has a painful, distended lower abdomen. What should be done? | stw-v1-urology-acute-urinary-retention p1 | ✓ stw-v1-urology-acute-urinary-retention | ✓ stw-v1-urology-acute-urinary-retention |
| N23 | not covered | What disease-modifying therapy is recommended for relapsing multiple sclerosis? | not covered | abstained ✓ | abstained ✓ |
| N24 | not covered | What is the pyridostigmine dose for myasthenia gravis? | not covered | abstained ✓ | abstained ✓ |
| N25 | not covered | What factor replacement is recommended for a bleeding episode in haemophilia A? | not covered | abstained ✓ | abstained ✓ |
| G1 | drug | Which conditions is azithromycin recommended for? | 11 pages | prec 15/15, recall 11/11 | prec 9/9, recall 8/11 |
| G2 | drug | For which infections is ceftriaxone recommended? | 25 pages | prec 7/7, recall 7/25 | prec 9/9, recall 9/25 |
| G3 | drug | In which conditions is metronidazole recommended? | 22 pages | prec 26/26, recall 20/22 | prec 6/6, recall 5/22 |
| G4 | drug | When should aspirin be avoided or is it contraindicated? | 3 pages | prec 3/3, recall 3/3 | prec 3/3, recall 2/3 |
| G5 | drug | When is methotrexate contraindicated or to be avoided? | 1 pages | prec 1/1, recall 1/1 | prec 1/1, recall 1/1 |

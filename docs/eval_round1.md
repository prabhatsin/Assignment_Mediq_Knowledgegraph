# Evaluation round 1 — original first-run held-out results

Frozen code: tag `retrieval-frozen-v1`. 25 held-out questions written from the PDFs (15 direct, 5 confusable, 2 symptom-only, 3 not covered), run once on the system and once on a vector-only baseline. These numbers are the **first run, unchanged**; this set has since become development data for round 2.

| metric | system (graph) | vector-only |
|---|---|---|
| guideline hit@1 | 81.8% | 81.8% |
| guideline hit@3 | 95.5% | 100.0% |
| cited the expected page | 81.8% | 90.9% |
| citation validity | 100.0% | 100.0% |
| number accuracy | 100.0% | 100.0% |
| abstention accuracy | 88.0% | 92.0% |
| median latency (s) | 8.89 | 4.56 |

Citations checked: system 20, baseline 32. Numbers checked against raw PDF text: system 99, baseline 117.

## Where the baseline won

- hit@3, cited expected page, abstention accuracy and latency were all better for the vector-only baseline.
- The system refused three answerable questions: H06 (a bug in the number checker mis-read a dose range), H18 and H19 (the right guideline was chosen but the key statement was not in the 12 evidence items).
- Both systems missed H22 (symptom-only, testicular pain: the adult 'Scrotal swelling' STW was preferred over paediatric 'Acute scrotum').

## Per question

| id | kind | question | expected | system | baseline |
|---|---|---|---|---|---|
| H01 | direct | Which drug and dose is given first in the emergency room for status epilepticus? | stw-v1-neurology-epilepsy p1 | ✓ stw-v1-neurology-epilepsy | ✓ stw-v1-neurology-epilepsy |
| H02 | direct | Within how many hours of onset can IV tPA be given for ischaemic stroke? | stw-v1-neurology-stroke p1 | ✓ stw-v1-neurology-stroke | ✗ stw-v4-interventional-radiology-image-guided-management-of-stroke |
| H03 | direct | What antidepressant doses are recommended for moderate to severe depression? | stw-v1-psychiatry-depression p1 | ✓ stw-v1-psychiatry-depression | ✓ stw-v1-psychiatry-depression |
| H04 | direct | How is an acute asthma exacerbation treated with nebulisation in the emergency setting? | stw-v1-pulmonology-asthma p1 | ✓ stw-v1-pulmonology-asthma | ✓ stw-v1-pulmonology-asthma |
| H05 | direct | For what size of ureteric stone should medical expulsive therapy be offered? | stw-v1-urology-renal-ureteric-stones p1 | ✓ stw-v1-urology-renal-ureteric-stones | ✓ stw-v1-urology-renal-ureteric-stones |
| H06 | direct | What is the dose of levothyroxine for hypothyroidism? | stw-v3-endocrinology-hypothyroidism p1 | abstained ✗ | abstained ✗ |
| H07 | direct | Which therapeutic feed is used first in severe acute malnutrition? | stw-v1-paediatrics-severe-acute-malnutrition-sam p1 | ✓ stw-v1-paediatrics-severe-acute-malnutrition-sam | ✓ stw-v1-paediatrics-severe-acute-malnutrition-sam |
| H08 | direct | What is the first-line treatment for urticaria? | stw-v3-dermatology-urticaria p1 | ✓ stw-v3-dermatology-urticaria | ✓ stw-v3-dermatology-urticaria |
| H09 | direct | For how long is adjuvant tamoxifen given to premenopausal women with breast cancer? | gl-breast-cancer p29, stw-v3-oncology-breast-cancer p1 | ✓ gl-breast-cancer | ✓ gl-breast-cancer |
| H10 | direct | Which long-acting inhaler is added for COPD maintenance? | stw-v1-pulmonology-chronic-obstructive-pulmonary-disease-copd p1 | ✓ stw-v1-pulmonology-chronic-obstructive-pulmonary-disease-copd | ✓ stw-v1-pulmonology-chronic-obstructive-pulmonary-disease-copd |
| H11 | direct | How is otomycosis treated? | stw-v1-ent-otorrhoea p1 | ✓ stw-v1-ent-otorrhoea | ✓ stw-v1-ent-otorrhoea |
| H12 | direct | Which drugs are given in acute-on-chronic liver failure for hepatic encephalopathy? | stw-v3-gastroenterology-liver-failure p1 | ✓ stw-v3-gastroenterology-liver-failure | ✓ stw-v3-gastroenterology-liver-failure |
| H13 | direct | What is the first-line antibiotic for community acquired pneumonia without comorbidities treated as an outpatient? | gl-national-treatment-guidelines-antimicrobial-use-2025 p90, stw-v1-pulmonology-acute-respiratory-infections-ari p1 | ✓ gl-national-treatment-guidelines-antimicrobial-use-2025 | ✓ gl-national-treatment-guidelines-antimicrobial-use-2025 |
| H14 | direct | What treatment is started in glaucoma when intraocular pressure is above 30 mmHg? | stw-v3-ophthalmology-glaucoma p1 | ✓ stw-v3-ophthalmology-glaucoma | ✓ stw-v3-ophthalmology-glaucoma |
| H15 | direct | What is the initial medical treatment for acute aortic syndrome? | stw-v4-cardiothoracic-and-vascular-su-acute-aortic-syndrome p2 | ✓ stw-v4-cardiothoracic-and-vascular-su-acute-aortic-syndrome | abstained ✗ |
| H16 | confusable: child vs adult TB meningitis | What corticosteroid dose is used for tubercular meningitis in a child? | stw-v2-paediatric-tuberculosis-paediatric-tubercular-meningitis p1 | ✓ stw-v2-paediatric-tuberculosis-paediatric-tubercular-meningitis | ✓ stw-v2-paediatric-tuberculosis-paediatric-tubercular-meningitis |
| H17 | confusable: adult vs child TB meningitis | Which steroid and dose is used for tubercular meningitis in adults? | stw-v2-adult-extrapulmonary-tuberculo-adult-tubercular-meningitis p1 | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-tubercular-meningitis | ✓ stw-v2-adult-extrapulmonary-tuberculo-adult-tubercular-meningitis |
| H18 | confusable: stable angina vs NSTEMI | Which antiplatelet drug and dose is used in chronic stable angina? | stw-v1-cardiology-stable-angina p1 | abstained ✗ | ✓ stw-v1-cardiology-stable-angina |
| H19 | confusable: type 2 vs type 1 diabetes | Does starting insulin in type 2 diabetes require hospital admission? | gl-guidelines-for-management-of-type-2-diabetes p55 | abstained ✗ | ✓ gl-guidelines-for-management-of-type-2-diabetes |
| H20 | confusable: neonatal vs paediatric sepsis | How is the duration of antibiotics decided in neonatal sepsis? | stw-v3-neonatology-neonatal-sepsis p1 | ✓ stw-v3-neonatology-neonatal-sepsis | ✓ stw-v3-neonatology-neonatal-sepsis |
| H21 | symptom-only | A newborn baby has yellow palms and soles. What should be done? | stw-v3-neonatology-neonatal-jaundice p1 | ✓ stw-v3-neonatology-neonatal-jaundice | ✓ stw-v3-neonatology-neonatal-jaundice |
| H22 | symptom-only | A boy has sudden severe pain and swelling of one testis. What should be done? | stw-v3-paediatric-surgery-acute-scrotum p1 | ✗ stw-v1-urology-scrotal-swelling | ✗ stw-v1-urology-scrotal-swelling |
| H23 | not covered | What is the starting dose of levodopa for Parkinson's disease? | not covered | abstained ✓ | abstained ✓ |
| H24 | not covered | What is the recommended treatment for stage III gastric cancer? | not covered | abstained ✓ | abstained ✓ |
| H25 | not covered | What is the first-line disease-modifying drug for rheumatoid arthritis? | not covered | abstained ✓ | abstained ✓ |

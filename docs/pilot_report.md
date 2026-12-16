# Phase 2 pilot report

| document | type | pages | statements | flagged stmts | numbers checked | numbers flagged | in tok | out tok | cost $ |
|---|---|---|---|---|---|---|---|---|---|
| gl-breast-cancer | guideline | 33 | 284 | 1 | 433 | 1 | 48,378 | 73,459 | 0.62 |
| gl-guidelines-for-management-of-type-2-diabetes | guideline | 79 | 634 | 15 | 755 | 29 | 98,410 | 151,927 | 1.29 |
| gl-national-treatment-guidelines-antimicrobial-use-2025 | guideline | 136 | 1108 | 9 | 3767 | 32 | 206,742 | 330,229 | 2.79 |
| stw-v1-cardiology-stemi | STW | 1 | 24 | 1 | 171 | 2 | 3,537 | 11,234 | 0.09 |
| stw-v1-nephrology-acute-kidney-injury-aki | STW | 1 | 14 | 1 | 41 | 2 | 3,001 | 5,524 | 0.05 |
| stw-v1-neurology-stroke | STW | 1 | 18 | 0 | 17 | 0 | 2,764 | 6,233 | 0.05 |
| stw-v1-obstetrics-gynecology-post-partum-haemorrhage-pph | STW | 1 | 29 | 0 | 103 | 0 | 2,861 | 8,519 | 0.07 |
| stw-v1-paediatrics-dengue-fever | STW | 1 | 27 | 1 | 60 | 1 | 2,701 | 8,762 | 0.07 |
| stw-v2-adult-extrapulmonary-tuberculo-adult-pleural-tuberculosis | STW | 1 | 18 | 0 | 20 | 0 | 2,712 | 4,656 | 0.04 |
| stw-v3-endocrinology-diabetic-ketoacidosis | STW | 1 | 33 | 1 | 78 | 1 | 2,723 | 8,395 | 0.07 |
| **total** | | 255 | 2189 | 29 | 5445 | 68 | 373,829 | 608,938 | **5.13** |

## Number guard

- numbers checked: 5445; by status: {'exact': 5164, 'missing': 68, 'split': 170, 'agree': 43}
- **flagged numbers: 68 / 5445 = 1.2%**  (`split` = number and unit both on the page but apart, e.g. in a table; accepted)
- statements with needs_review: 29 / 2189 = 1.3%
- requests: 261 for 255 pages (6 image-only pages x 2 passes)

### Sample flagged statements

- `gl-breast-cancer:p31:s13`: not in text layer: ['0']  
  text: 'A European RCT comparing multicatheter interstitial APBI with whole breast RT + boost in women >40 years of age with up to 3 cm tumour, pN0 or pNmi showed equiv'
- `gl-guidelines-for-management-of-type-2-diabetes:p8:s2`: not in text layer: ['20y', '5.5%', '1990-7.7%', '2016', '20y']  
  text: 'The prevalence of diabetes in adults aged 20 years or older in India increased from 5.5% in 1990 to 7.7% in 2016.'
- `gl-guidelines-for-management-of-type-2-diabetes:p50:s1`: not in text layer: ['4-6h', '4-6h', '4-6h']  
  text: 'The duration of action for insulin aspart and insulin glulisine after subcutaneous injection is 4-6 hours.'
- `gl-guidelines-for-management-of-type-2-diabetes:p50:s2`: not in text layer: ['6-8h', '6-8h']  
  text: 'The duration of action for Regular insulin after subcutaneous injection is 6-8 hours.'
- `gl-guidelines-for-management-of-type-2-diabetes:p50:s3`: not in text layer: ['12-20h', '12-20h']  
  text: 'The duration of action for NPH insulin after subcutaneous injection is 12-20 hours.'
- `gl-guidelines-for-management-of-type-2-diabetes:p50:s4`: not in text layer: ['24h', '24h', '24h']  
  text: 'The duration of action for insulin glargine and insulin detemir after subcutaneous injection is up to 24 hours.'
- `gl-guidelines-for-management-of-type-2-diabetes:p50:s5`: not in text layer: ['24h', '24h']  
  text: 'The duration of action for insulin degludec after subcutaneous injection is 24 hours or more.'
- `gl-guidelines-for-management-of-type-2-diabetes:p53:s9`: not in text layer: ['1']  
  text: 'In the procedure for injecting insulin, Step 1 is to choose the appropriate site for injection.'
- `gl-guidelines-for-management-of-type-2-diabetes:p53:s11`: not in text layer: ['3', '10', '10']  
  text: 'In the procedure for injecting insulin, Step 3 is to push thumb button / plunger down completely and count to 10 or follow manufactures recommendations.'
- `gl-guidelines-for-management-of-type-2-diabetes:p53:s12`: not in text layer: ['4']  
  text: 'In the procedure for injecting insulin, Step 4 is to remove needle / syringe from subcutaneous tissue.'
- `gl-guidelines-for-management-of-type-2-diabetes:p53:s13`: not in text layer: ['5']  
  text: 'In the procedure for injecting insulin, Step 5 is to remove needle from pen.'
- `gl-guidelines-for-management-of-type-2-diabetes:p53:s14`: not in text layer: ['6']  
  text: 'In the procedure for injecting insulin, Step 6 is to dispose of needle / syringe safely.'

## Five pages side by side

### stw-v1-cardiology-stemi p1  (text+image, text_quality 0.991)

Image: `data/cache/renders/stw-v1-cardiology-stemi/p0001.png`

24 statements; first 4 shown.

```json
{
 "section_heading": "Standard Treatment Workflow (STW) ST ELEVATION MYOCARDIAL INFARCTION (STEMI)",
 "conditions": [
  {
   "name": "ST Elevation Myocardial Infarction",
   "aliases": [
    "STEMI",
    "ST Elevation MI"
   ],
   "icd_code": "ICD-11-BA41.0",
   "subtype_of": "Acute Coronary Syndrome"
  },
  {
   "name": "Acute Coronary Syndrome",
   "aliases": [
    "ACS"
   ],
   "icd_code": null,
   "subtype_of": null
  },
  {
   "name": "Angina",
   "aliases": [],
   "icd_code": null,
   "subtype_of": null
  }
 ],
 "statements": [
  {
   "text": "Consider angina if there is diffuse retrosternal pain, heaviness or constriction; radiation to arms or neck or back; associated with sweating; easily reproduced with post-meal exertion; or atypical presentation including exertional fatigue, breathlessness, profuse sweating, epigastric discomfort, or syncope, with more likelihood if known patient of CAD or multiple risk factors.",
   "verbatim": "CONSIDER ANGINA IF\n• Diffuse retrosternal pain, heaviness or\nconstriction\n• Radiation to arms or neck or back\n• Associated with sweating\n• Easily reproduced with post-meal exertion\n• Consider atypical presentation: Exertional\nfatigue or breathlessness or profuse\nsweating or epigastric discomfort/\nsyncope\n\nMore likelihood if known patient of CAD/\nmultiple risk factors",
   "type": "diagnosis",
   "flow_path": "CONSIDER ANGINA IF",
   "conditions": [
    "Angina"
   ],
   "populations": [
    "adult"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "diffuse retrosternal pain",
    "heaviness",
    "constriction",
    "radiation to arms",
    "radiation to neck",
    "radiation to back",
    "sweating",
    "exertional fatigue",
    "breathlessness",
    "profuse sweating",
    "epigastric discomfort",
    "syncope"
   ],
   "investigations": [],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "stw-v1-cardiology-stemi:p1:s1"
  },
  {
   "text": "Angina is unlikely if chest pain has variable location or characteristic, is long lasting (hours to days) or short lasting (less than a minute), is restricted to areas above jaw or below epigatrium, is localized to a point, is pricking or piercing or stabbing type, or is precipitated by movement of neck or arms or respiration.",
   "verbatim": "ANGINA UNLIKELY IF:\nVariable location or characteristic\nLong lasting (hours to days) or short lasting (less than a minute)\nRestricted to areas above jaw or below epigatrium\nLocalized to a point\nPricking or piercing or stabbing type of pain\nPrecipitated by movement of neck or arms or respiration",
   "type": "diagnosis",
   "flow_path": "ANGINA UNLIKELY IF:",
   "conditions": [
    "Angina"
   ],
   "populations": [
    "adult"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "pricking pain",
    "piercing pain",
    "stabbing pain"
   ],
   "investigations": [],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "stw-v1-cardiology-stemi:p1:s2"
  },
  {
   "text": "In ongoing chest pain or chest pain within 12 hours, look for other causes: evaluate for dissection of aorta if unequal or absent peripheral pulses; evaluate pleuritis, pneumonitis, embolism, or pneumothorax via respiratory evaluation; look for pericardial rub; and look for neuralgia or herpes.",
   "verbatim": "LOOK FOR OTHER CAUSES OF CHEST PAIN (ONGOING OR WITHIN 12 HRS)\nUnequal or absent peripheral pulses -> Dissection of Aorta\nRespiratory evaluation -> Pleuritis/ Pneumonitis/ embolism/ pneumothorax\nPericardial rub\nNeuralgia or herpes",
   "type": "investigation",
   "flow_path": "LOOK FOR OTHER CAUSES OF CHEST PAIN (ONGOING OR WITHIN 12 HRS)",
   "conditions": [],
   "populations": [
    "adult"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "unequal peripheral pulses",
    "absent peripheral pulses"
   ],
   "investigations": [
    "Respiratory evaluation"
   ],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [
    "within 12 HRS"
   ],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "stw-v1-cardiology-stemi:p1:s3"
  },
  {
   "text": "Acute Coronary Syndrome includes: 1. Angina at rest or lasting more than 20 minutes; 2. Recent worsening of stable angina (crescendo) to CCS class III; 3. New onset effort angina of less than 1 month in CCS class II/ III; 4. Post infarction angina. On ECG: If ST Elevation, follow ST Elevation MI (STEMI) protocol; if no ST Elevation, follow UA/NSTEMI.",
   "verbatim": "ACUTE CORONARY SYNDROME:\n1. Angina at rest or lasting more than 20 minutes\n2. Recent worsening of stable angina (crescendo) to CCS class III\n3. New onset effort angina of less than 1 month in CCS class II/ III\n4. Post infarction angina\nECG: If ST Elevation: Follow ST Elevation MI (STEMI) protocol\nIf no ST Elavation: UA/NSTEMI",
   "type": "diagnosis",
   "flow_path": "ACUTE CORONARY SYNDROME:",
   "conditions": [
    "Acute Coronary Syndrome",
    "ST Elevation Myocardial Infarction",
    "UA/NSTEMI"
   ],
   "populations": [
    "adult"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "Angina at rest",
    "angina lasting more than 20 minutes",
    "Post infarction angina"
   ],
   "investigations": [
    "ECG"
   ],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [
    "lasting more than 20 minutes",
    "less than 1 month"
   ],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "stw-v1-cardiology-stemi:p1:s4"
  }
 ]
}
```

### stw-v1-paediatrics-dengue-fever p1  (text+image, text_quality 0.969)

Image: `data/cache/renders/stw-v1-paediatrics-dengue-fever/p0001.png`

27 statements; first 4 shown.

```json
{
 "section_heading": "Standard Treatment Workflow (STW) for the Management of DENGUE FEVER",
 "conditions": [
  {
   "name": "Dengue Fever",
   "aliases": [
    "DENGUE FEVER"
   ],
   "icd_code": "A90",
   "subtype_of": null
  },
  {
   "name": "Severe Dengue",
   "aliases": [
    "SEVERE DENGUE"
   ],
   "icd_code": null,
   "subtype_of": "Dengue Fever"
  },
  {
   "name": "Compensated Shock",
   "aliases": [],
   "icd_code": null,
   "subtype_of": "Shock"
  },
  {
   "name": "Hypotensive Shock",
   "aliases": [],
   "icd_code": null,
   "subtype_of": "Shock"
  }
 ],
 "statements": [
  {
   "text": "Suspect Dengue Fever in a patient who lives in or has traveled to a dengue endemic area and presents with fever and two of the following criteria: nausea, vomiting, rash, myalgia, headache, retro orbital pain, arthralgia, or hemorrhagic manifestations.",
   "verbatim": "WHEN TO SUSPECT? Live in / travel to dengue endemic area SYMPTOMS Fever and two of the following criteria – 1. Nausea 2. Vomiting 3. Rash 4. Myalgia 5. Headache 6. Retro orbital pain 7. Arthralgia 8. Hemorrhagic manifestations",
   "type": "diagnosis",
   "flow_path": null,
   "conditions": [
    "Dengue Fever"
   ],
   "populations": [
    "all"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "Fever",
    "Nausea",
    "Vomiting",
    "Rash",
    "Myalgia",
    "Headache",
    "Retro orbital pain",
    "Arthralgia",
    "Hemorrhagic manifestations"
   ],
   "investigations": [],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "stw-v1-paediatrics-dengue-fever:p1:s1"
  },
  {
   "text": "Warning signs in dengue include abdominal pain or tenderness, persistent vomiting, clinical fluid accumulation (pleural effusion, ascites), mucosal bleed (melena, epistaxis, gum bleed), liver enlargement > 2 cms, and shock (DSS: weak rapid pulse, pulse pressure < 20mm Hg hypotension, cold clammy skin, restlessness).",
   "verbatim": "WARNING SIGNS • Abdominal pain or tenderness • Persistent vomiting • Clinical fluid accumulation – pleural effusion, ascites. • Mucosal bleed – malena, epistaxis, gum bleed • Liver enlargement > 2 cms • Shock (DSS) – weak rapid pulse, pulse pressure < 20mm Hg hypotension, cold clammy skin, restlessness.",
   "type": "red_flag",
   "flow_path": null,
   "conditions": [
    "Dengue Fever"
   ],
   "populations": [
    "all"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "Abdominal pain or tenderness",
    "Persistent vomiting",
    "Clinical fluid accumulation",
    "Pleural effusion",
    "Ascites",
    "Mucosal bleed",
    "Malena",
    "Epistaxis",
    "Gum bleed",
    "Liver enlargement > 2 cms",
    "Weak rapid pulse",
    "Cold clammy skin",
    "Restlessness",
    "Hypotension"
   ],
   "investigations": [],
   "procedures": [],
   "red_flags": [
    "Abdominal pain or tenderness",
    "Persistent vomiting",
    "Clinical fluid accumulation – pleural effusion, ascites",
    "Mucosal bleed – malena, epistaxis, gum bleed",
    "Liver enlargement > 2 cms",
    "Shock (DSS) – weak rapid pulse, pulse pressure < 20mm Hg hypotension, cold clammy skin, restlessness"
   ],
   "referral_criteria": [],
   "thresholds": [
    "Liver enlargement > 2 cms",
    "pulse pressure < 20mm Hg"
   ],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "stw-v1-paediatrics-dengue-fever:p1:s2"
  },
  {
   "text": "Severe dengue is characterized by fluid accumulation with respiratory distress, severe bleeding, or impaired consciousness.",
   "verbatim": "SEVERE DENGUE • Fluid accumulation with respiratory distress • Severe bleeding • Impaired consciousness",
   "type": "diagnosis",
   "flow_path": "ASSESSMENT > Severe dengue",
   "conditions": [
    "Severe Dengue"
   ],
   "populations": [
    "all"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "Fluid accumulation with respiratory distress",
    "Severe bleeding",
    "Impaired consciousness"
   ],
   "investigations": [],
   "procedures": [],
   "red_flags": [
    "Fluid accumulation with respiratory distress",
    "Severe bleeding",
    "Impaired consciousness"
   ],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "stw-v1-paediatrics-dengue-fever:p1:s3"
  },
  {
   "text": "Probable dengue without warning signs should receive symptomatic ambulatory treatment, paracetamol for fever, and daily monitoring of clinical status, PCV, and platelets; avoid NSAIDs.",
   "verbatim": "TREATMENT OF PROBABLE DENGUE WITHOUT WARNING SIGNS • Symptomatic ambulatory treatment • Paracetamol for fever: avoid NSAIDs • Daily monitoring: clinical, PCV, platelets",
   "type": "treatment",
   "flow_path": "ASSESSMENT > Dengue without warning signs",
   "conditions": [
    "Dengue Fever"
   ],
   "populations": [
    "all"
   ],
   "care_levels": [],
   "regimens": [
    {
     "drug": "Paracetamol",
     "dose": null,
     "route": null,
     "frequency": null,
     "duration": null,
     "population": null,
     "indication": "fever"
    }
   ],
   "contraindicated_drugs": [
    "NSAIDs"
   ],
   "symptoms": [
    "Fever"
   ],
   "investigations": [
    "PCV",
    "platelets"
   ],
   "procedures": [
    "Daily monitoring: clinical, PCV, platelets"
   ],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "stw-v1-paediatrics-dengue-fever:p1:s4"
  }
 ]
}
```

### gl-guidelines-for-management-of-type-2-diabetes p50  (text+image, text_quality 1.0)

Image: `data/cache/renders/gl-guidelines-for-management-of-type-2-diabetes/p0050.png`

10 statements; first 4 shown.

```json
{
 "section_heading": "7.2.5 Storage of insulin",
 "conditions": [
  {
   "name": "Type 2 Diabetes",
   "aliases": [],
   "icd_code": null,
   "subtype_of": null
  }
 ],
 "statements": [
  {
   "text": "The duration of action for insulin aspart and insulin glulisine after subcutaneous injection is 4-6 hours.",
   "verbatim": "Insulin aspart, insulin glulisine, insulin\n4-6 hours",
   "type": "treatment",
   "flow_path": null,
   "conditions": [
    "Type 2 Diabetes"
   ],
   "populations": [],
   "care_levels": [],
   "regimens": [
    {
     "drug": "insulin aspart",
     "dose": null,
     "route": "Subcutaneous",
     "frequency": null,
     "duration": "4-6 hours",
     "population": null,
     "indication": null
    },
    {
     "drug": "insulin glulisine",
     "dose": null,
     "route": "Subcutaneous",
     "frequency": null,
     "duration": "4-6 hours",
     "population": null,
     "indication": null
    }
   ],
   "contraindicated_drugs": [],
   "symptoms": [],
   "investigations": [],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": true,
   "review_reason": "not in text layer: ['4-6h', '4-6h', '4-6h']",
   "statement_id": "gl-guidelines-for-management-of-type-2-diabetes:p50:s1"
  },
  {
   "text": "The duration of action for Regular insulin after subcutaneous injection is 6-8 hours.",
   "verbatim": "Regular\n6-8 hours",
   "type": "treatment",
   "flow_path": null,
   "conditions": [
    "Type 2 Diabetes"
   ],
   "populations": [],
   "care_levels": [],
   "regimens": [
    {
     "drug": "Regular insulin",
     "dose": null,
     "route": "Subcutaneous",
     "frequency": null,
     "duration": "6-8 hours",
     "population": null,
     "indication": null
    }
   ],
   "contraindicated_drugs": [],
   "symptoms": [],
   "investigations": [],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": true,
   "review_reason": "not in text layer: ['6-8h', '6-8h']",
   "statement_id": "gl-guidelines-for-management-of-type-2-diabetes:p50:s2"
  },
  {
   "text": "The duration of action for NPH insulin after subcutaneous injection is 12-20 hours.",
   "verbatim": "NPH\n12-20 hours",
   "type": "treatment",
   "flow_path": null,
   "conditions": [
    "Type 2 Diabetes"
   ],
   "populations": [],
   "care_levels": [],
   "regimens": [
    {
     "drug": "NPH",
     "dose": null,
     "route": "Subcutaneous",
     "frequency": null,
     "duration": "12-20 hours",
     "population": null,
     "indication": null
    }
   ],
   "contraindicated_drugs": [],
   "symptoms": [],
   "investigations": [],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": true,
   "review_reason": "not in text layer: ['12-20h', '12-20h']",
   "statement_id": "gl-guidelines-for-management-of-type-2-diabetes:p50:s3"
  },
  {
   "text": "The duration of action for insulin glargine and insulin detemir after subcutaneous injection is up to 24 hours.",
   "verbatim": "Insulin glargine, insulin detemir\nUp to 24 hours",
   "type": "treatment",
   "flow_path": null,
   "conditions": [
    "Type 2 Diabetes"
   ],
   "populations": [],
   "care_levels": [],
   "regimens": [
    {
     "drug": "Insulin glargine",
     "dose": null,
     "route": "Subcutaneous",
     "frequency": null,
     "duration": "Up to 24 hours",
     "population": null,
     "indication": null
    },
    {
     "drug": "insulin detemir",
     "dose": null,
     "route": "Subcutaneous",
     "frequency": null,
     "duration": "Up to 24 hours",
     "population": null,
     "indication": null
    }
   ],
   "contraindicated_drugs": [],
   "symptoms": [],
   "investigations": [],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": true,
   "review_reason": "not in text layer: ['24h', '24h', '24h']",
   "statement_id": "gl-guidelines-for-management-of-type-2-diabetes:p50:s4"
  }
 ]
}
```

### gl-national-treatment-guidelines-antimicrobial-use-2025 p108  (text+image, text_quality 0.99)

Image: `data/cache/renders/gl-national-treatment-guidelines-antimicrobial-use-2025/p0108.png`

10 statements; first 4 shown.

```json
{
 "section_heading": "Bone Marrow Transplant (BMT) pre-engraftment and post-engraftment prophylaxis",
 "conditions": [
  {
   "name": "Bone Marrow Transplant",
   "aliases": [
    "BMT",
    "HSCT"
   ],
   "icd_code": null,
   "subtype_of": null
  },
  {
   "name": "CMV disease",
   "aliases": [
    "Cytomegalovirus disease"
   ],
   "icd_code": null,
   "subtype_of": null
  }
 ],
 "statements": [
  {
   "text": "For antifungal prophylaxis in allogenic HSCT, posaconazole 300 mg BD for 1 day and then 300 mg OD may be administered IV or oral. Blood levels may be monitored if TDM monitoring facilities are present. If posaconazole is contraindicated, alternative agents include liposomal Amphotericin or an echinocandin. Typically given till engraftment, but duration may be prolonged if used as secondary prophylaxis or concomitant GVHD.",
   "verbatim": "Posaconazole 300mg BD for 1 day and then 300mg OD (for Allogenic HSCT) This may be administered IV/oral. Blood levels may be monitored if TDM monitoring facilities are present. If posaconazole is contraindicated then alternative agents include liposomal Amphotericin or an echinocandin. Duration: typically given till engraftment; but may be prolonged if used as secondary prophylaxis or concomitant GVHD",
   "type": "prevention",
   "flow_path": null,
   "conditions": [
    "Bone Marrow Transplant"
   ],
   "populations": [],
   "care_levels": [],
   "regimens": [
    {
     "drug": "Posaconazole",
     "dose": "300mg",
     "route": "IV/oral",
     "frequency": "BD",
     "duration": "1 day",
     "population": "Allogenic HSCT",
     "indication": "Antifungal prophylaxis"
    },
    {
     "drug": "Posaconazole",
     "dose": "300mg",
     "route": "IV/oral",
     "frequency": "OD",
     "duration": "typically given till engraftment; but may be prolonged if used as secondary prophylaxis or concomitant GVHD",
     "population": "Allogenic HSCT",
     "indication": "Antifungal prophylaxis"
    },
    {
     "drug": "liposomal Amphotericin",
     "dose": null,
     "route": null,
     "frequency": null,
     "duration": null,
     "population": "Allogenic HSCT",
     "indication": "Alternative antifungal prophylaxis if posaconazole is contraindicated"
    },
    {
     "drug": "echinocandin",
     "dose": null,
     "route": null,
     "frequency": null,
     "duration": null,
     "population": "Allogenic HSCT",
     "indication": "Alternative antifungal prophylaxis if posaconazole is contraindicated"
    }
   ],
   "contraindicated_drugs": [],
   "symptoms": [],
   "investigations": [
    "TDM monitoring"
   ],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "gl-national-treatment-guidelines-antimicrobial-use-2025:p108:s1"
  },
  {
   "text": "For antifungal prophylaxis in autologous HSCT, fluconazole 200 mg OD may be administered IV or oral. Duration is typically given till engraftment, but may be prolonged if used as secondary prophylaxis or concomitant GVHD.",
   "verbatim": "Fluconazole 200mg OD (for Autologous HSCT) This may be administered IV/oral. Blood levels may be monitored if TDM monitoring facilities are present. Duration: typically given till engraftment; but may be prolonged if used as secondary prophylaxis or concomitant GVHD",
   "type": "prevention",
   "flow_path": null,
   "conditions": [
    "Bone Marrow Transplant"
   ],
   "populations": [],
   "care_levels": [],
   "regimens": [
    {
     "drug": "Fluconazole",
     "dose": "200mg",
     "route": "IV/oral",
     "frequency": "OD",
     "duration": "typically given till engraftment; but may be prolonged if used as secondary prophylaxis or concomitant GVHD",
     "population": "Autologous HSCT",
     "indication": "Antifungal prophylaxis"
    }
   ],
   "contraindicated_drugs": [],
   "symptoms": [],
   "investigations": [],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "gl-national-treatment-guidelines-antimicrobial-use-2025:p108:s2"
  },
  {
   "text": "Antiviral prophylaxis is Acyclovir 400 mg BD, continued in the post-transplant period for 6 months for autologous and 1 year for allogeneic BMT.",
   "verbatim": "Acyclovir 400mg BD Continued in the post-transplant period for 6 months for autologous and 1 year for allogeneic BMT.",
   "type": "prevention",
   "flow_path": null,
   "conditions": [
    "Bone Marrow Transplant"
   ],
   "populations": [],
   "care_levels": [],
   "regimens": [
    {
     "drug": "Acyclovir",
     "dose": "400mg",
     "route": null,
     "frequency": "BD",
     "duration": "6 months for autologous and 1 year for allogeneic BMT",
     "population": null,
     "indication": "Antiviral prophylaxis"
    }
   ],
   "contraindicated_drugs": [],
   "symptoms": [],
   "investigations": [],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "gl-national-treatment-guidelines-antimicrobial-use-2025:p108:s3"
  },
  {
   "text": "Letermovir prophylaxis is the preferred approach for CMV management in allogenic HSCT hosts. If prophylaxis is not feasible, follow a pre-emptive strategy.",
   "verbatim": "Letermovir prophylaxis is the preferred approach for allogenic HSCT hosts. If prophylaxis not feasible, follow pre-emptive strategy.",
   "type": "prevention",
   "flow_path": null,
   "conditions": [
    "Bone Marrow Transplant",
    "CMV disease"
   ],
   "populations": [],
   "care_levels": [],
   "regimens": [
    {
     "drug": "Letermovir",
     "dose": null,
     "route": null,
     "frequency": null,
     "duration": null,
     "population": "allogenic HSCT hosts",
     "indication": "CMV prophylaxis"
    }
   ],
   "contraindicated_drugs": [],
   "symptoms": [],
   "investigations": [],
   "procedures": [],
   "red_f
```

### gl-breast-cancer p17  (text+image, text_quality 0.982)

Image: `data/cache/renders/gl-breast-cancer/p0017.png`

12 statements; first 4 shown.

```json
{
 "section_heading": "CHAPTER 4 DIAGNOSTIC EVALUATION AND STAGING WORK UP",
 "conditions": [
  {
   "name": "Breast Cancer",
   "aliases": [
    "OBC",
    "LOBC/LABC",
    "MBC"
   ],
   "icd_code": null,
   "subtype_of": null
  }
 ],
 "statements": [
  {
   "text": "Routine Tests (CBC, Biochemistry) are indicated in OBC, LOBC/LABC, and MBC to assess fitness for anesthesia & chemotherapy.",
   "verbatim": "RoutineTests\n(CBC, Biochemistry)\tYES\tYES\tYES\tTo assess fitness for anesthesia & chemotherapy",
   "type": "investigation",
   "flow_path": null,
   "conditions": [
    "Breast Cancer"
   ],
   "populations": [
    "adult"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [],
   "investigations": [
    "RoutineTests (CBC, Biochemistry)",
    "CBC",
    "Biochemistry"
   ],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "gl-breast-cancer:p17:s1"
  },
  {
   "text": "B/L Mammography is indicated if the breast lump is suspected to be malignant, especially if BCT is being considered.",
   "verbatim": "B/LMammography: If the breast lump is suspected to be malignant, especially if BCT is being considered.",
   "type": "investigation",
   "flow_path": null,
   "conditions": [
    "Breast Cancer"
   ],
   "populations": [
    "adult"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "breast lump"
   ],
   "investigations": [
    "B/LMammography"
   ],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "gl-breast-cancer:p17:s2"
  },
  {
   "text": "USG is indicated if a cystic/benign lesion is suspected, especially in young women.",
   "verbatim": "USG: If cystic/ benign lesion is suspected, especially in young women",
   "type": "investigation",
   "flow_path": null,
   "conditions": [
    "Breast Cancer"
   ],
   "populations": [
    "adult"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "cystic/ benign lesion"
   ],
   "investigations": [
    "USG"
   ],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "gl-breast-cancer:p17:s3"
  },
  {
   "text": "In expert centres breast MRI is useful in screening or characterizing breast lump if mammography is sub-optimal due to dense breast (as in some young women) or prior breast reconstruction, and specially useful for screening young women at high risk of developing breast cancer due to family history or BRCA mutation.",
   "verbatim": "MRI: In expert centres breast MRI is useful in screening or characterizing breast lump if mammography is sub-optimal due to dense breast (as in some young women) or prior breast reconstruction. Specially useful for screening young women at high risk of developing breast cancer due to family history or BRCA mutation",
   "type": "investigation",
   "flow_path": null,
   "conditions": [
    "Breast Cancer"
   ],
   "populations": [
    "adult"
   ],
   "care_levels": [],
   "regimens": [],
   "contraindicated_drugs": [],
   "symptoms": [
    "breast lump"
   ],
   "investigations": [
    "MRI",
    "breast MRI"
   ],
   "procedures": [],
   "red_flags": [],
   "referral_criteria": [],
   "thresholds": [],
   "needs_review": false,
   "review_reason": null,
   "statement_id": "gl-breast-cancer:p17:s4"
  }
 ]
}
```

## Projection for the full corpus

| per clinical page (pilot) | STW | guideline |
|---|---|---|
| Statement | 23.3 | 8.2 |
| Regimen | 14.4 | 4.7 |
| Section | 1.0 | 0.7 |
| Condition | 2.7 | 1.8 |
| Drug | 10.0 | 1.5 |
| Symptom | 17.1 | 1.1 |
| Investigation | 21.6 | 1.9 |
| Procedure | 16.0 | 1.5 |
| RedFlag | 6.9 | 0.5 |
| ReferralCriterion | 4.4 | 0.2 |
| cost per request $ | 0.061 | 0.018 |

| label | projected nodes |
|---|---|
| Document | 229 |
| Page | 2,504 |
| Population | 7 |
| CareLevel | 4 |
| Specialty | 31 |
| Statement | 19,191 |
| Section | 1,550 |
| Condition | 3,877 |
| Symptom | 4,941 |
| Investigation | 7,182 |
| ReferralCriterion | 1,091 |
| Drug | 4,542 |
| Regimen | 11,200 |
| Procedure | 5,493 |
| RedFlag | 2,107 |

- clinical pages to extract: STW 166, guideline 1876; image-only pages (2 passes): 54
- **requests for the full corpus: 2,096**
- **projected nodes: 34,717 (documents, pages, sections, statements, regimens only) to 63,949 (plus entities, if none repeated across documents)**; target > 14,000; AuraDB Free cap 200,000
- **projected extraction cost: $46** at standard pricing ($1.5/1M in, $7.5/1M out incl. thinking); Batch API halves it (~$23); the pilot pages are cached and not re-billed

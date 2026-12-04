/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Silver
Script: Silver Stored Procedure
Procedure: Silver.Load_Silver

Description:
    Cleans Bronze.FAERS_Raw and loads Silver.FAERS_Clean.

    Cleaning rules:
        1. Trim text; turn '' and 'nan' into NULL.
        2. Convert text to BIGINT / INT / DECIMAL / DATE.
        3. age outside 0-120        -> NULL
           weight_kg outside 0.4-400 -> NULL.
        4. sex kept only if F or M.
        5. role_label added from role_cod.
        6. dose_form_category derived from dose_form.
        7. outcome_severity derived from outcomes.
        8. Country codes mapped to country names.
        9. indication_category derived from indication.
       10. Duplicates removed: one row per (primaryid, drug_seq),
           keeping the earliest ingestion_id.
       11. dq_date_conflict = 1 when start_date > end_date
           (rows are kept, only flagged).

    No parameters. Run with: EXEC Silver.Load_Silver;
=============================================================
*/

USE FAERS_DataWarehouse;
GO

CREATE OR ALTER PROCEDURE Silver.Load_Silver
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE
        @StartTime  DATETIME2 = SYSDATETIME(),
        @RowsBronze BIGINT,
        @RowsSilver BIGINT;

    BEGIN TRY

        SELECT @RowsBronze = COUNT_BIG(*)
        FROM Bronze.FAERS_Raw;

        PRINT '===================================================';
        PRINT 'Loading Silver Layer';
        PRINT '===================================================';

        BEGIN TRANSACTION;

        PRINT '>> Truncating Table: Silver.FAERS_Clean';

        TRUNCATE TABLE Silver.FAERS_Clean;

        PRINT '>> Inserting Data Into: Silver.FAERS_Clean';

        ;WITH cleaned AS
        (
            SELECT
                TRY_CAST(primaryid AS BIGINT) AS primaryid,
                TRY_CAST(drug_seq AS INT) AS drug_seq,
                TRY_CAST(caseid AS BIGINT) AS caseid,
                TRY_CAST(caseversion AS INT) AS caseversion,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(quarter)), ''),
                    'nan'
                ) AS quarter,

                UPPER(
                    NULLIF(
                        NULLIF(LTRIM(RTRIM(role_cod)), ''),
                        'nan'
                    )
                ) AS role_cod,

                UPPER(
                    NULLIF(
                        NULLIF(LTRIM(RTRIM(drugname)), ''),
                        'nan'
                    )
                ) AS drugname,

                UPPER(
                    NULLIF(
                        NULLIF(LTRIM(RTRIM(prod_ai)), ''),
                        'nan'
                    )
                ) AS prod_ai,

                UPPER(
                    NULLIF(
                        NULLIF(LTRIM(RTRIM(route)), ''),
                        'nan'
                    )
                ) AS route,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(dose_vbm)), ''),
                    'nan'
                ) AS dose_vbm,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(dose_amt)), ''),
                    'nan'
                ) AS dose_amt,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(dose_unit)), ''),
                    'nan'
                ) AS dose_unit,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(dose_form)), ''),
                    'nan'
                ) AS dose_form,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(dose_freq)), ''),
                    'nan'
                ) AS dose_freq,

                UPPER(
                    NULLIF(
                        NULLIF(LTRIM(RTRIM(dechal)), ''),
                        'nan'
                    )
                ) AS dechal,

                UPPER(
                    NULLIF(
                        NULLIF(LTRIM(RTRIM(rechal)), ''),
                        'nan'
                    )
                ) AS rechal,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(indication)), ''),
                    'nan'
                ) AS indication,

                CASE
                    WHEN UPPER(LTRIM(RTRIM(sex))) IN ('M', 'MALE')
                        THEN 'Male'

                    WHEN UPPER(LTRIM(RTRIM(sex))) IN ('F', 'FEMALE')
                        THEN 'Female'
                END AS sex,

                CASE
                    WHEN TRY_CAST(age AS DECIMAL(10,2)) BETWEEN 0 AND 120
                        THEN TRY_CAST(age AS DECIMAL(6,2))
                END AS age_years,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(age_group)), ''),
                    'nan'
                ) AS age_group,

                CASE
                    WHEN TRY_CAST(weight_kg AS DECIMAL(10,2))
                         BETWEEN 0.4 AND 400
                        THEN TRY_CAST(weight_kg AS DECIMAL(7,2))
                END AS weight_kg,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(occp_cod)), ''),
                    'nan'
                ) AS occp_cod,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(reporter_country)), ''),
                    'nan'
                ) AS reporter_country,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(occr_country)), ''),
                    'nan'
                ) AS occr_country,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(i_f_code)), ''),
                    'nan'
                ) AS i_f_code,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(rept_cod)), ''),
                    'nan'
                ) AS rept_cod,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(side_effects)), ''),
                    'nan'
                ) AS side_effects,

                NULLIF(
                    NULLIF(LTRIM(RTRIM(outcomes)), ''),
                    'nan'
                ) AS outcomes,

                TRY_CONVERT(DATE, event_date, 23) AS event_date,
                TRY_CONVERT(DATE, start_date, 23) AS start_date,
                TRY_CONVERT(DATE, end_date, 23) AS end_date,
                TRY_CONVERT(DATE, init_fda_dt, 112) AS init_fda_dt,
                TRY_CONVERT(DATE, fda_dt, 112) AS fda_dt,

                CAST(
                    TRY_CAST(therapy_duration_days AS FLOAT)
                    AS INT
                ) AS therapy_duration_days,

                ingestion_id,
                source_file,

                ROW_NUMBER() OVER
                (
                    PARTITION BY
                        TRY_CAST(primaryid AS BIGINT),
                        TRY_CAST(drug_seq AS INT)
                    ORDER BY ingestion_id
                ) AS rn

            FROM Bronze.FAERS_Raw

            WHERE TRY_CAST(primaryid AS BIGINT) IS NOT NULL
              AND TRY_CAST(drug_seq AS INT) IS NOT NULL
        )

        INSERT INTO Silver.FAERS_Clean
        (
            primaryid,
            drug_seq,
            caseid,
            caseversion,
            quarter,
            role_cod,
            role_label,
            drugname,
            prod_ai,
            route,
            dose_vbm,
            dose_amt,
            dose_unit,
            dose_form,
            dose_form_category,
            dose_freq,
            dechal,
            rechal,
            indication,
            indication_category,
            sex,
            age_years,
            age_group,
            weight_kg,
            occp_cod,
            reporter_country,
            occr_country,
            i_f_code,
            rept_cod,
            side_effects,
            outcomes,
            outcome_severity,
            event_date,
            start_date,
            end_date,
            init_fda_dt,
            fda_dt,
            therapy_duration_days,
            dq_date_conflict,
            ingestion_id,
            source_file
        )

        SELECT
            primaryid,
            drug_seq,
            caseid,
            caseversion,
            quarter,
            role_cod,

            /* Role Label */
            CASE role_cod
                WHEN 'PS' THEN 'Primary Suspect'
                WHEN 'SS' THEN 'Secondary Suspect'
                WHEN 'C'  THEN 'Concomitant'
                WHEN 'I'  THEN 'Interacting'
                ELSE 'Unknown'
            END AS role_label,

            drugname,
            prod_ai,
            route,
            dose_vbm,
            dose_amt,
            dose_unit,
            dose_form,

            /* Dose Form Category */
            CASE
                WHEN form_value IS NULL
                  OR form_value IN
                  (
                      '',
                      'UNKNOWN',
                      'UNKNOWN FORMULATION',
                      'UNK',
                      '***',
                      'OTHER',
                      'OPEN LABEL',
                      'INVESTIGATIONAL DOSAGE FORM'
                  )
                    THEN NULL

                WHEN form_value LIKE '%TABLET%'
                  OR form_value LIKE '%TAB%'
                  OR form_value LIKE '%CAPSULE%'
                  OR form_value LIKE '%CAP%'
                  OR form_value LIKE '%PILL%'
                  OR form_value LIKE '%COATED%'
                  OR form_value LIKE '%ORODISPERSIBLE%'
                  OR form_value LIKE '%CACHET%'
                  OR form_value LIKE '%TROCHE%'
                  OR form_value LIKE '%PASTILLE%'
                    THEN 'Oral Solid'

                WHEN form_value LIKE '%INJECTION%'
                  OR form_value LIKE '%INJECTABLE%'
                  OR form_value LIKE '%INFUSION%'
                  OR form_value LIKE '%INTRAVENOUS%'
                  OR form_value LIKE '%SUBCUTANEOUS%'
                  OR form_value LIKE '%INTRAMUSCULAR%'
                  OR form_value LIKE '%LYOPHILIZED%'
                  OR form_value LIKE '%IV%'
                  OR form_value LIKE '%VIAL%'
                  OR form_value LIKE '%AMPOULE%'
                  OR form_value LIKE '%PUMP%'
                    THEN 'Parenteral/Injectable'

                WHEN form_value LIKE '%ORAL SOLUTION%'
                  OR form_value LIKE '%ORAL LIQUID%'
                  OR form_value LIKE '%ORAL DROPS%'
                  OR form_value LIKE '%PERORAL%'
                  OR form_value LIKE '%ELIXIR%'
                  OR form_value LIKE '%SYRUP%'
                  OR form_value LIKE '%SUSPENSION%'
                  OR form_value LIKE '%EMULSION%'
                    THEN 'Oral Liquid/Suspension'

                WHEN form_value LIKE '%INHALATION%'
                  OR form_value LIKE '%INHALER%'
                  OR form_value LIKE '%NEBULISER%'
                  OR form_value LIKE '%AEROSOL%'
                  OR form_value LIKE '%VAPOUR%'
                  OR form_value LIKE '%GAS%'
                  OR form_value LIKE '%POWDER FOR INHALATION%'
                    THEN 'Inhalation'

                WHEN form_value LIKE '%SPRAY%'
                  OR form_value LIKE '%NASAL%'
                  OR form_value LIKE '%NOSE%'
                  OR form_value LIKE '%DROPS%'
                    THEN 'Nasal/Drops'

                WHEN form_value LIKE '%CREAM%'
                  OR form_value LIKE '%OINTMENT%'
                  OR form_value LIKE '%GEL%'
                  OR form_value LIKE '%PATCH%'
                  OR form_value LIKE '%TRANSDERMAL%'
                  OR form_value LIKE '%TOPICAL%'
                  OR form_value LIKE '%LOTION%'
                  OR form_value LIKE '%CUTANEOUS%'
                  OR form_value LIKE '%TAPE%'
                  OR form_value LIKE '%POULTICE%'
                    THEN 'Topical/Transdermal'

                WHEN form_value LIKE '%EYE%'
                  OR form_value LIKE '%OPHTHALMIC%'
                  OR form_value LIKE '%EAR%'
                  OR form_value LIKE '%OTIC%'
                    THEN 'Ophthalmic/Otic'

                WHEN form_value LIKE '%VAGINAL%'
                  OR form_value LIKE '%RING%'
                  OR form_value LIKE '%RECTAL%'
                  OR form_value LIKE '%SUPPOSITORY%'
                  OR form_value LIKE '%ANUS%'
                  OR form_value LIKE '%URETHRAL%'
                    THEN 'Rectal/Vaginal/Local'

                ELSE
                    UPPER(LEFT(LTRIM(RTRIM(dose_form)), 1))
                    +
                    LOWER(
                        SUBSTRING(
                            LTRIM(RTRIM(dose_form)),
                            2,
                            LEN(dose_form)
                        )
                    )
            END AS dose_form_category,

            dose_freq,
            dechal,
            rechal,
            indication,

            /* =================================================
               Indication Category
               Converted from Python Mapping
               ================================================= */
            CASE

                /* Python:
                   if val is None / empty -> Other/Unknown
                */
                WHEN indication_value IS NULL
                  OR indication_value = ''
                    THEN 'Other/Unknown'

                /* 1. Cancer Therapy */
                WHEN indication_value LIKE '%cancer%'
                  OR indication_value LIKE '%malignant%'
                  OR indication_value LIKE '%tumour%'
                  OR indication_value LIKE '%tumor%'
                  OR indication_value LIKE '%leukaemia%'
                  OR indication_value LIKE '%leukemia%'
                  OR indication_value LIKE '%carcinoma%'
                  OR indication_value LIKE '%melanoma%'
                  OR indication_value LIKE '%neoplasm%'
                  OR indication_value LIKE '%myeloma%'
                  OR indication_value LIKE '%lymphoma%'
                  OR indication_value LIKE '%metastases%'
                  OR indication_value LIKE '%chemotherapy%'
                    THEN 'Cancer Therapy'

                /* 2. Type 2 Diabetes */
                WHEN indication_value LIKE '%type 2 diabetes%'
                  OR indication_value LIKE '%type ii diabetes%'
                    THEN 'Type 2 Diabetes'

                /* 3. Cardiac */
                WHEN indication_value LIKE '%cardiac%'
                  OR indication_value LIKE '%heart%'
                  OR indication_value LIKE '%coronary%'
                  OR indication_value LIKE '%myocardial%'
                  OR indication_value LIKE '%fibrillation%'
                  OR indication_value LIKE '%arrhythmia%'
                  OR indication_value LIKE '%angina%'
                  OR indication_value LIKE '%infarction%'
                  OR indication_value LIKE '%cardiovascular%'
                  OR indication_value LIKE '%atrial%'
                  OR indication_value LIKE '%ventricular%'
                  OR indication_value LIKE '%embolism%'
                  OR indication_value LIKE '%thrombosis%'
                  OR indication_value LIKE '%stroke%'
                  OR indication_value LIKE '%hypertension%'
                  OR indication_value LIKE '%hypertensive%'
                    THEN 'Cardiac'

                /* 4. Psychiatric / Psychological */
                WHEN indication_value LIKE '%depression%'
                  OR indication_value LIKE '%depressive%'
                  OR indication_value LIKE '%anxiety%'
                  OR indication_value LIKE '%psychological%'
                  OR indication_value LIKE '%bipolar%'
                  OR indication_value LIKE '%schizophrenia%'
                  OR indication_value LIKE '%psychosis%'
                  OR indication_value LIKE '%insomnia%'
                  OR indication_value LIKE '%sleep disorder%'
                  OR indication_value LIKE '%panic%'
                  OR indication_value LIKE '%adhd%'
                  OR indication_value LIKE '%attention deficit%'
                    THEN 'Psychiatric/Psychological'

                /* 5. Immunological / Immune */
                WHEN indication_value LIKE '%immune%'
                  OR indication_value LIKE '%immunodeficiency%'
                  OR indication_value LIKE '%autoimmune%'
                  OR indication_value LIKE '%immunosuppression%'
                  OR indication_value LIKE '%transplant%'
                  OR indication_value LIKE '%graft%'
                  OR indication_value LIKE '%atopic dermatitis%'
                    THEN 'Immunological/Immune'

                /* 6. Allergy & Asthma */
                WHEN indication_value LIKE '%allergy%'
                  OR indication_value LIKE '%allergic%'
                  OR indication_value LIKE '%asthma%'
                  OR indication_value LIKE '%seasonal allergy%'
                  OR indication_value LIKE '%rhinitis%'
                  OR indication_value LIKE '%urticaria%'
                  OR indication_value LIKE '%anaphylaxis%'
                    THEN 'Allergy & Asthma'

                /* 7. Inflammatory Diseases */
                WHEN indication_value LIKE '%arthritis%'
                  OR indication_value LIKE '%crohn%'
                  OR indication_value LIKE '%colitis%'
                  OR indication_value LIKE '%psoriasis%'
                  OR indication_value LIKE '%lupus%'
                  OR indication_value LIKE '%inflammatory%'
                  OR indication_value LIKE '%rheumatoid%'
                  OR indication_value LIKE '%ankylosing%'
                  OR indication_value LIKE '%spondylitis%'
                    THEN 'Inflammatory Diseases'

                /* 8. Gastrointestinal */
                WHEN indication_value LIKE '%gastric%'
                  OR indication_value LIKE '%gastro%'
                  OR indication_value LIKE '%reflux%'
                  OR indication_value LIKE '%gerd%'
                  OR indication_value LIKE '%ulcer%'
                  OR indication_value LIKE '%constipation%'
                  OR indication_value LIKE '%diarrhoea%'
                  OR indication_value LIKE '%diarrhea%'
                  OR indication_value LIKE '%nausea%'
                  OR indication_value LIKE '%vomiting%'
                  OR indication_value LIKE '%bowel%'
                  OR indication_value LIKE '%dyspepsia%'
                    THEN 'Gastrointestinal (GIT)'

                /* 9. Renal */
                WHEN indication_value LIKE '%renal%'
                  OR indication_value LIKE '%kidney%'
                  OR indication_value LIKE '%nephro%'
                  OR indication_value LIKE '%dialysis%'
                  OR indication_value LIKE '%glomerulo%'
                  OR indication_value LIKE '%urinary tract infection%'
                  OR indication_value LIKE '%uti%'
                    THEN 'Renal'

                /* 10. Neural */
                WHEN indication_value LIKE '%neural%'
                  OR indication_value LIKE '%neuro%'
                  OR indication_value LIKE '%nervous%'
                  OR indication_value LIKE '%epilepsy%'
                  OR indication_value LIKE '%seizure%'
                  OR indication_value LIKE '%parkinson%'
                  OR indication_value LIKE '%migraine%'
                  OR indication_value LIKE '%sclerosis%'
                  OR indication_value LIKE '%neuropathy%'
                  OR indication_value LIKE '%paralysis%'
                    THEN 'Neural'

                /* 11. Respiratory */
                WHEN indication_value LIKE '%respiratory%'
                  OR indication_value LIKE '%pulmonary%'
                  OR indication_value LIKE '%copd%'
                  OR indication_value LIKE '%bronchitis%'
                  OR indication_value LIKE '%lung%'
                  OR indication_value LIKE '%pneumonia%'
                  OR indication_value LIKE '%cough%'
                  OR indication_value LIKE '%dyspnoea%'
                  OR indication_value LIKE '%covid%'
                  OR indication_value LIKE '%tuberculosis%'
                    THEN 'Respiratory'

                /* 12. Musculoskeletal */
                WHEN indication_value LIKE '%musculoskeletal%'
                  OR indication_value LIKE '%muscle%'
                  OR indication_value LIKE '%bone%'
                  OR indication_value LIKE '%osteoporosis%'
                  OR indication_value LIKE '%fracture%'
                  OR indication_value LIKE '%myalgia%'
                  OR indication_value LIKE '%spasm%'
                  OR indication_value LIKE '%back pain%'
                  OR indication_value LIKE '%skeletal%'
                    THEN 'Musculoskeletal'

                /* Python final return */
                ELSE 'Other Indications'

            END AS indication_category,

            sex,
            age_years,
            age_group,
            weight_kg,
            occp_cod,

            /* Reporter Country */
            CASE UPPER(LTRIM(RTRIM(reporter_country)))
                WHEN 'AE' THEN 'United Arab Emirates'
                WHEN 'AF' THEN 'Afghanistan'
                WHEN 'AR' THEN 'Argentina'
                WHEN 'AT' THEN 'Austria'
                WHEN 'AU' THEN 'Australia'
                WHEN 'BD' THEN 'Bangladesh'
                WHEN 'BE' THEN 'Belgium'
                WHEN 'BF' THEN 'Burkina Faso'
                WHEN 'BG' THEN 'Bulgaria'
                WHEN 'BR' THEN 'Brazil'
                WHEN 'BY' THEN 'Belarus'
                WHEN 'CA' THEN 'Canada'
                WHEN 'CH' THEN 'Switzerland'
                WHEN 'CL' THEN 'Chile'
                WHEN 'CM' THEN 'Cameroon'
                WHEN 'CN' THEN 'China'
                WHEN 'CO' THEN 'Colombia'
                WHEN 'CR' THEN 'Costa Rica'
                WHEN 'CY' THEN 'Cyprus'
                WHEN 'CZ' THEN 'Czech Republic'
                WHEN 'DE' THEN 'Germany'
                WHEN 'DK' THEN 'Denmark'
                WHEN 'DO' THEN 'Dominican Republic'
                WHEN 'EC' THEN 'Ecuador'
                WHEN 'EE' THEN 'Estonia'
                WHEN 'EG' THEN 'Egypt'
                WHEN 'ES' THEN 'Spain'
                WHEN 'EU' THEN 'European Union'
                WHEN 'FI' THEN 'Finland'
                WHEN 'FJ' THEN 'Fiji'
                WHEN 'FR' THEN 'France'
                WHEN 'GB' THEN 'United Kingdom'
                WHEN 'GE' THEN 'Georgia'
                WHEN 'GH' THEN 'Ghana'
                WHEN 'GR' THEN 'Greece'
                WHEN 'GT' THEN 'Guatemala'
                WHEN 'HK' THEN 'Hong Kong'
                WHEN 'HN' THEN 'Honduras'
                WHEN 'HR' THEN 'Croatia'
                WHEN 'HU' THEN 'Hungary'
                WHEN 'ID' THEN 'Indonesia'
                WHEN 'IE' THEN 'Ireland'
                WHEN 'IL' THEN 'Israel'
                WHEN 'IN' THEN 'India'
                WHEN 'IQ' THEN 'Iraq'
                WHEN 'IR' THEN 'Iran'
                WHEN 'IT' THEN 'Italy'
                WHEN 'JO' THEN 'Jordan'
                WHEN 'JP' THEN 'Japan'
                WHEN 'KE' THEN 'Kenya'
                WHEN 'KH' THEN 'Cambodia'
                WHEN 'KP' THEN 'North Korea'
                WHEN 'KR' THEN 'South Korea'
                WHEN 'KW' THEN 'Kuwait'
                WHEN 'KZ' THEN 'Kazakhstan'
                WHEN 'LB' THEN 'Lebanon'
                WHEN 'LT' THEN 'Lithuania'
                WHEN 'LU' THEN 'Luxembourg'
                WHEN 'LV' THEN 'Latvia'
                WHEN 'MM' THEN 'Myanmar'
                WHEN 'MT' THEN 'Malta'
                WHEN 'MX' THEN 'Mexico'
                WHEN 'MY' THEN 'Malaysia'
                WHEN 'NC' THEN 'New Caledonia'
                WHEN 'NI' THEN 'Nicaragua'
                WHEN 'NL' THEN 'Netherlands'
                WHEN 'NO' THEN 'Norway'
                WHEN 'NZ' THEN 'New Zealand'
                WHEN 'PA' THEN 'Panama'
                WHEN 'PE' THEN 'Peru'
                WHEN 'PH' THEN 'Philippines'
                WHEN 'PK' THEN 'Pakistan'
                WHEN 'PL' THEN 'Poland'
                WHEN 'PR' THEN 'Puerto Rico'
                WHEN 'PS' THEN 'Palestine'
                WHEN 'PT' THEN 'Portugal'
                WHEN 'RO' THEN 'Romania'
                WHEN 'RS' THEN 'Serbia'
                WHEN 'RU' THEN 'Russia'
                WHEN 'SA' THEN 'Saudi Arabia'
                WHEN 'SD' THEN 'Sudan'
                WHEN 'SE' THEN 'Sweden'
                WHEN 'SG' THEN 'Singapore'
                WHEN 'SI' THEN 'Slovenia'
                WHEN 'SK' THEN 'Slovakia'
                WHEN 'TH' THEN 'Thailand'
                WHEN 'TN' THEN 'Tunisia'
                WHEN 'TR' THEN 'Turkey'
                WHEN 'TW' THEN 'Taiwan'
                WHEN 'UA' THEN 'Ukraine'
                WHEN 'UM' THEN 'United States Minor Outlying Islands'
                WHEN 'US' THEN 'United States'
                WHEN 'UZ' THEN 'Uzbekistan'
                WHEN 'VN' THEN 'Vietnam'
                WHEN 'ZA' THEN 'South Africa'
                WHEN 'ZW' THEN 'Zimbabwe'
                ELSE reporter_country
            END AS reporter_country,

            /* Occurrence Country */
            CASE UPPER(LTRIM(RTRIM(occr_country)))
                WHEN 'AE' THEN 'United Arab Emirates'
                WHEN 'AF' THEN 'Afghanistan'
                WHEN 'AR' THEN 'Argentina'
                WHEN 'AT' THEN 'Austria'
                WHEN 'AU' THEN 'Australia'
                WHEN 'BD' THEN 'Bangladesh'
                WHEN 'BE' THEN 'Belgium'
                WHEN 'BF' THEN 'Burkina Faso'
                WHEN 'BG' THEN 'Bulgaria'
                WHEN 'BR' THEN 'Brazil'
                WHEN 'BY' THEN 'Belarus'
                WHEN 'CA' THEN 'Canada'
                WHEN 'CH' THEN 'Switzerland'
                WHEN 'CL' THEN 'Chile'
                WHEN 'CM' THEN 'Cameroon'
                WHEN 'CN' THEN 'China'
                WHEN 'CO' THEN 'Colombia'
                WHEN 'CR' THEN 'Costa Rica'
                WHEN 'CY' THEN 'Cyprus'
                WHEN 'CZ' THEN 'Czech Republic'
                WHEN 'DE' THEN 'Germany'
                WHEN 'DK' THEN 'Denmark'
                WHEN 'DO' THEN 'Dominican Republic'
                WHEN 'EC' THEN 'Ecuador'
                WHEN 'EE' THEN 'Estonia'
                WHEN 'EG' THEN 'Egypt'
                WHEN 'ES' THEN 'Spain'
                WHEN 'EU' THEN 'European Union'
                WHEN 'FI' THEN 'Finland'
                WHEN 'FJ' THEN 'Fiji'
                WHEN 'FR' THEN 'France'
                WHEN 'GB' THEN 'United Kingdom'
                WHEN 'GE' THEN 'Georgia'
                WHEN 'GH' THEN 'Ghana'
                WHEN 'GR' THEN 'Greece'
                WHEN 'GT' THEN 'Guatemala'
                WHEN 'HK' THEN 'Hong Kong'
                WHEN 'HN' THEN 'Honduras'
                WHEN 'HR' THEN 'Croatia'
                WHEN 'HU' THEN 'Hungary'
                WHEN 'ID' THEN 'Indonesia'
                WHEN 'IE' THEN 'Ireland'
                WHEN 'IL' THEN 'Israel'
                WHEN 'IN' THEN 'India'
                WHEN 'IQ' THEN 'Iraq'
                WHEN 'IR' THEN 'Iran'
                WHEN 'IT' THEN 'Italy'
                WHEN 'JO' THEN 'Jordan'
                WHEN 'JP' THEN 'Japan'
                WHEN 'KE' THEN 'Kenya'
                WHEN 'KH' THEN 'Cambodia'
                WHEN 'KP' THEN 'North Korea'
                WHEN 'KR' THEN 'South Korea'
                WHEN 'KW' THEN 'Kuwait'
                WHEN 'KZ' THEN 'Kazakhstan'
                WHEN 'LB' THEN 'Lebanon'
                WHEN 'LT' THEN 'Lithuania'
                WHEN 'LU' THEN 'Luxembourg'
                WHEN 'LV' THEN 'Latvia'
                WHEN 'MM' THEN 'Myanmar'
                WHEN 'MT' THEN 'Malta'
                WHEN 'MX' THEN 'Mexico'
                WHEN 'MY' THEN 'Malaysia'
                WHEN 'NC' THEN 'New Caledonia'
                WHEN 'NI' THEN 'Nicaragua'
                WHEN 'NL' THEN 'Netherlands'
                WHEN 'NO' THEN 'Norway'
                WHEN 'NZ' THEN 'New Zealand'
                WHEN 'PA' THEN 'Panama'
                WHEN 'PE' THEN 'Peru'
                WHEN 'PH' THEN 'Philippines'
                WHEN 'PK' THEN 'Pakistan'
                WHEN 'PL' THEN 'Poland'
                WHEN 'PR' THEN 'Puerto Rico'
                WHEN 'PS' THEN 'Palestine'
                WHEN 'PT' THEN 'Portugal'
                WHEN 'RO' THEN 'Romania'
                WHEN 'RS' THEN 'Serbia'
                WHEN 'RU' THEN 'Russia'
                WHEN 'SA' THEN 'Saudi Arabia'
                WHEN 'SD' THEN 'Sudan'
                WHEN 'SE' THEN 'Sweden'
                WHEN 'SG' THEN 'Singapore'
                WHEN 'SI' THEN 'Slovenia'
                WHEN 'SK' THEN 'Slovakia'
                WHEN 'TH' THEN 'Thailand'
                WHEN 'TN' THEN 'Tunisia'
                WHEN 'TR' THEN 'Turkey'
                WHEN 'TW' THEN 'Taiwan'
                WHEN 'UA' THEN 'Ukraine'
                WHEN 'UM' THEN 'United States Minor Outlying Islands'
                WHEN 'US' THEN 'United States'
                WHEN 'UZ' THEN 'Uzbekistan'
                WHEN 'VN' THEN 'Vietnam'
                WHEN 'ZA' THEN 'South Africa'
                WHEN 'ZW' THEN 'Zimbabwe'
                ELSE occr_country
            END AS occr_country,

            i_f_code,
            rept_cod,
            side_effects,
            outcomes,

            /* Outcome Severity */
            CASE
                WHEN outcomes IS NULL
                    THEN NULL

                WHEN EXISTS
                (
                    SELECT 1
                    FROM STRING_SPLIT(outcomes, ';')
                    WHERE UPPER(LTRIM(RTRIM(value))) = 'DE'
                )
                    THEN 'Fatal'

                WHEN EXISTS
                (
                    SELECT 1
                    FROM STRING_SPLIT(outcomes, ';')
                    WHERE UPPER(LTRIM(RTRIM(value)))
                          IN ('LT', 'HO', 'DS', 'CA')
                )
                    THEN 'Severe'

                WHEN EXISTS
                (
                    SELECT 1
                    FROM STRING_SPLIT(outcomes, ';')
                    WHERE UPPER(LTRIM(RTRIM(value))) = 'OT'
                )
                    THEN 'Other'

                ELSE 'Unknown'
            END AS outcome_severity,

            event_date,
            start_date,
            end_date,
            init_fda_dt,
            fda_dt,
            therapy_duration_days,

            CASE
                WHEN start_date > end_date THEN 1
                ELSE 0
            END AS dq_date_conflict,

            ingestion_id,
            source_file

        FROM cleaned

        /* Normalize Dose Form */
        CROSS APPLY
        (
            SELECT UPPER(
                LTRIM(RTRIM(
                    REPLACE(
                        REPLACE(
                            REPLACE(
                                dose_form,
                                CHAR(9), ' '
                            ),
                            CHAR(10), ' '
                        ),
                        CHAR(13), ' '
                    )
                ))
            ) AS form_value
        ) AS normalized_form

        /* Normalize Indication */
        CROSS APPLY
        (
            SELECT LOWER(
                LTRIM(RTRIM(indication))
            ) AS indication_value
        ) AS normalized_indication

        WHERE rn = 1;

        SET @RowsSilver = @@ROWCOUNT;

        COMMIT TRANSACTION;

        PRINT '===================================================';
        PRINT 'Silver Layer Loading Completed Successfully';
        PRINT '===================================================';
        PRINT 'Bronze Rows:        '
            + CAST(@RowsBronze AS NVARCHAR(20));

        PRINT 'Silver Rows:        '
            + CAST(@RowsSilver AS NVARCHAR(20));

        PRINT 'Rows Removed:       '
            + CAST(
                @RowsBronze - @RowsSilver
                AS NVARCHAR(20)
            );

        PRINT 'Total Duration:     '
            + CAST(
                DATEDIFF(
                    SECOND,
                    @StartTime,
                    SYSDATETIME()
                )
                AS NVARCHAR(20)
            )
            + ' seconds';

        PRINT '===================================================';

    END TRY

    BEGIN CATCH

        IF XACT_STATE() != 0
            ROLLBACK TRANSACTION;

        PRINT '===================================================';
        PRINT 'ERROR OCCURRED DURING SILVER LOADING';
        PRINT '===================================================';

        PRINT 'Error Message: '
            + ERROR_MESSAGE();

        PRINT 'Error Number: '
            + CAST(
                ERROR_NUMBER()
                AS NVARCHAR(20)
            );

        PRINT 'Error State: '
            + CAST(
                ERROR_STATE()
                AS NVARCHAR(20)
            );

        PRINT '===================================================';

        THROW;

    END CATCH
END;
GO
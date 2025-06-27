# Configuration example for testing the FastAPI service

SAMPLE_XDR_CONFIG = {
    "goals": [
        {
            "goal_id": 6,
            "goal_name": "Maximize the percentage of visitors who complete desired actions",
            "kpi_categories": [
                {
                    "kpi_category_id": 2,
                    "kpi_category_name": "Conversion",
                    "kpis": [
                        {
                            "kpi_id": 9,
                            "kpi_name": "Conversion Rate",
                            "metrics": [
                                {
                                    "metric_id": 10,
                                    "metric_name": "Form Loaded",
                                    "events": [
                                        {
                                            "event_id": 1,
                                            "event_name": "event40",
                                            "event_details": None,
                                            "event_scope": "Global",
                                            "event_trigger_type": "Pageload"
                                        }
                                    ]
                                },
                                {
                                    "metric_id": 11,
                                    "metric_name": "Form Started",
                                    "events": [
                                        {
                                            "event_id": 2,
                                            "event_name": "event41",
                                            "event_details": None,
                                            "event_scope": "Global",
                                            "event_trigger_type": "Non-Pageload"
                                        }
                                    ]
                                }
                            ],
                            "dimensions": [
                                {
                                    "dimension_id": 6,
                                    "dimension_name": "Form Name",
                                    "dimension_details": None,
                                    "evars": [
                                        {
                                            "evar_id": 1,
                                            "evar_name": "eVar41",
                                            "evar_details": None,
                                            "data_layer_path": ["form.name"]
                                        }
                                    ]
                                },
                                {
                                    "dimension_id": 7,
                                    "dimension_name": "Form Category",
                                    "dimension_details": None,
                                    "evars": [
                                        {
                                            "evar_id": 2,
                                            "evar_name": "eVar42",
                                            "evar_details": None,
                                            "data_layer_path": ["form.category"]
                                        }
                                    ]
                                }
                            ]
                        }
                    ]
                }
            ]
        }
    ],
    "project_title": "Test Implementation",
    "project_details": None,
    "project_domain": "www.testing15.com",
    "project_platform": "web"
}

SAMPLE_CREDENTIALS = {
    "client_secret": "p8e-gFEJ3oP4Rcr4YnkYwMI3usR1BxG-fQDB",
    "api_key": "e6658088e43947e1a735fb03d55a22bc",
    "ims_org": "71A2F92C57DB73627F000101@AdobeOrg",
    "technical_account_id": "string",
    "ims": "ims-na1.adobelogin.com",
    "scopes": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
    "company_id": "COb1810b6d6b6e44b396ec27f59817a292"
}
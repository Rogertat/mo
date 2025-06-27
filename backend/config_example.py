# Configuration example for testing the FastAPI service
# Generated on: 2025-06-27T11:52:55.439Z

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = {
    "goals": [
        {
            "goal_id": 6,
            "goal_name": "Maximize the percentage of visitors who complete desired actions, driving revenue growth and customer acquisition",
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
                                    "events": [
                                        {
                                            "event_id": 1,
                                            "event_name": "event40",
                                            "event_details": null
                                        }
                                    ],
                                    "metric_id": 10,
                                    "metric_name": "Form Loaded"
                                },
                                {
                                    "events": [
                                        {
                                            "event_id": 2,
                                            "event_name": "event41",
                                            "event_details": null
                                        }
                                    ],
                                    "metric_id": 11,
                                    "metric_name": "Form Started"
                                },
                                {
                                    "events": [
                                        {
                                            "event_id": 3,
                                            "event_name": "event42",
                                            "event_details": null
                                        }
                                    ],
                                    "metric_id": 12,
                                    "metric_name": "Form Completed"
                                },
                                {
                                    "events": [
                                        {
                                            "event_id": 4,
                                            "event_name": "event43",
                                            "event_details": null
                                        }
                                    ],
                                    "metric_id": 13,
                                    "metric_name": "Form Steps Completed"
                                },
                                {
                                    "events": [
                                        {
                                            "event_id": 5,
                                            "event_name": "event44",
                                            "event_details": null
                                        }
                                    ],
                                    "metric_id": 14,
                                    "metric_name": "Abandonment"
                                },
                                {
                                    "events": [
                                        {
                                            "event_id": 6,
                                            "event_name": "event45",
                                            "event_details": null
                                        }
                                    ],
                                    "metric_id": 15,
                                    "metric_name": "Form Completion Time"
                                },
                                {
                                    "events": [
                                        {
                                            "event_id": 7,
                                            "event_name": "event46",
                                            "event_details": null
                                        }
                                    ],
                                    "metric_id": 16,
                                    "metric_name": "Validation Errors"
                                },
                                {
                                    "events": [
                                        {
                                            "event_id": 1750260780145,
                                            "event_name": "event58",
                                            "event_details": null
                                        }
                                    ],
                                    "metric_id": 1750260780145,
                                    "metric_name": "test123"
                                }
                            ],
                            "dimensions": [
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 6,
                                    "dimension_name": "Form Name",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 7,
                                    "dimension_name": "Form Category",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 8,
                                    "dimension_name": "Application Status",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 9,
                                    "dimension_name": "Field Abandonment",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 10,
                                    "dimension_name": "Validation Error Name with Field Name",
                                    "dimension_details": null
                                }
                            ]
                        }
                    ]
                }
            ]
        },
        {
            "goal_id": 13,
            "goal_name": "Ensure that users can efficiently find relavant information through the internal search function and better engagement with the bank's digital offerings",
            "kpi_categories": []
        },
        {
            "goal_id": 10,
            "goal_name": "Increase user engagement with specific calls-to-action (CTAs) to drive conversions and revenue",
            "kpi_categories": [
                {
                    "kpi_category_id": 3,
                    "kpi_category_name": "Traffic and Engagement",
                    "kpis": [
                        {
                            "kpi_id": 16,
                            "kpi_name": "Internal Search",
                            "metrics": [
                                {
                                    "events": [],
                                    "metric_id": 31,
                                    "metric_name": "Searches with Result"
                                },
                                {
                                    "events": [],
                                    "metric_id": 32,
                                    "metric_name": "Searches without Result"
                                },
                                {
                                    "events": [],
                                    "metric_id": 33,
                                    "metric_name": "Search Result Click"
                                }
                            ],
                            "dimensions": [
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 21,
                                    "dimension_name": "Search Keyword",
                                    "dimension_details": null
                                }
                            ]
                        },
                        {
                            "kpi_id": 13,
                            "kpi_name": "Click-Through Rate (CTR)",
                            "metrics": [
                                {
                                    "events": [],
                                    "metric_id": 27,
                                    "metric_name": "Internal Campaign Clicks"
                                }
                            ],
                            "dimensions": [
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 17,
                                    "dimension_name": "Internal Campaign Category",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 18,
                                    "dimension_name": "Internal Campaign Title",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 19,
                                    "dimension_name": "Internal Campaign CTA Text",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 20,
                                    "dimension_name": "Internal Campaign Slot",
                                    "dimension_details": null
                                }
                            ]
                        }
                    ]
                },
                {
                    "kpi_category_id": 3,
                    "kpi_category_name": "Traffic and Engagement",
                    "kpis": [
                        {
                            "kpi_id": 16,
                            "kpi_name": "Internal Search",
                            "metrics": [
                                {
                                    "events": [],
                                    "metric_id": 31,
                                    "metric_name": "Searches with Result"
                                },
                                {
                                    "events": [],
                                    "metric_id": 32,
                                    "metric_name": "Searches without Result"
                                },
                                {
                                    "events": [],
                                    "metric_id": 33,
                                    "metric_name": "Search Result Click"
                                }
                            ],
                            "dimensions": [
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 21,
                                    "dimension_name": "Search Keyword",
                                    "dimension_details": null
                                }
                            ]
                        },
                        {
                            "kpi_id": 13,
                            "kpi_name": "Click-Through Rate (CTR)",
                            "metrics": [
                                {
                                    "events": [],
                                    "metric_id": 27,
                                    "metric_name": "Internal Campaign Clicks"
                                }
                            ],
                            "dimensions": [
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 17,
                                    "dimension_name": "Internal Campaign Category",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 18,
                                    "dimension_name": "Internal Campaign Title",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 19,
                                    "dimension_name": "Internal Campaign CTA Text",
                                    "dimension_details": null
                                },
                                {
                                    "evars": [],
                                    "properties": [],
                                    "dimension_id": 20,
                                    "dimension_name": "Internal Campaign Slot",
                                    "dimension_details": null
                                }
                            ]
                        }
                    ]
                }
            ]
        }
    ],
    "project_title": "Canara Bank",
    "project_details": null,
    "project_domain": "www.onlinesbi.sbi",
    "project_platform": "web"
}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = {
    "client_secret": "p8e-gFEJ3oP4Rcr4YnkYwMI3usR1BxG-fQDB",
    "api_key": "e6658088e43947e1a735fb03d55a22bc",
    "ims_org": "71A2F92C57DB73627F000101@AdobeOrg",
    "technical_account_id": "your_technical_account_id_here",
    "ims": "ims-na1.adobelogin.com",
    "scopes": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
    "company_id": "COb1810b6d6b6e44b396ec27f59817a292",
    "client_id": "e6658088e43947e1a735fb03d55a22bc",
    "scope": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
    "access_token": "mock_access_token_1751025145835",
    "organization_id": "71A2F92C57DB73627F000101@AdobeOrg",
    "property_name": "01|onlinesbi.sbi|Web",
    "property_id": "mock_property_1751025161412",
    "domain": "www.onlinesbi.sbi",
    "report_suite_dev": "ageo1xxsincid7329",
    "report_suite_staging": "ageo1xxsincid7329",
    "report_suite_prod": "ageo1xxsincid7329",
    "project_id": 121,
    "project_name": "Canara Bank"
}

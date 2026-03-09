# Configuration example for testing the FastAPI service
# Generated on: 2026-03-09T12:36:21.322383+00:00

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = {
    "project_id": 1152,
    "created_date": "2026-03-09T12:36:21.338Z",
    "updated_date": "2026-03-09T12:36:21.338Z",
    "project_title": "Kotak Project",
    "project_domain": "kotak.bank.in/en/home.html",
    "project_platform": "Web",
    "details": {
        "goals": [
            {
                "goal_id": 6,
                "goal_name": "Maximize the percentage of visitors who complete desired actions, driving revenue growth and customer acquisition",
                "kpi_categories": [
                    {
                        "kpis": [
                            {
                                "kpi_id": 9,
                                "metrics": [
                                    {
                                        "events": [
                                            {
                                                "event_id": 1,
                                                "event_name": "event40",
                                                "event_scope": "Multiple",
                                                "event_details": null,
                                                "event_trigger_type": "Page Load",
                                                "datalayer_event_name": "formLoad"
                                            }
                                        ],
                                        "metric_id": 10,
                                        "metric_name": "Form Load"
                                    },
                                    {
                                        "events": [
                                            {
                                                "event_id": 2,
                                                "event_name": "event41",
                                                "event_scope": "Multiple",
                                                "event_details": null,
                                                "event_trigger_type": "Non-Page Load",
                                                "datalayer_event_name": "formStart"
                                            },
                                            {
                                                "event_id": 22,
                                                "event_name": "event8",
                                                "event_scope": "Global",
                                                "event_details": null,
                                                "event_trigger_type": "Pageload",
                                                "datalayer_event_name": null
                                            }
                                        ],
                                        "metric_id": 11,
                                        "metric_name": "Form Start"
                                    },
                                    {
                                        "events": [
                                            {
                                                "event_id": 3,
                                                "event_name": "event42",
                                                "event_scope": "Multiple",
                                                "event_details": null,
                                                "event_trigger_type": "Page Load",
                                                "datalayer_event_name": "formComplete"
                                            }
                                        ],
                                        "metric_id": 12,
                                        "metric_name": "Form Complete"
                                    },
                                    {
                                        "events": [
                                            {
                                                "event_id": 4,
                                                "event_name": "event43",
                                                "event_scope": "Multiple",
                                                "event_details": null,
                                                "event_trigger_type": "Non-Page Load",
                                                "datalayer_event_name": "formStepsComplete"
                                            }
                                        ],
                                        "metric_id": 13,
                                        "metric_name": "Form Steps Complete"
                                    },
                                    {
                                        "events": [
                                            {
                                                "event_id": 5,
                                                "event_name": "event44",
                                                "event_scope": "Multiple",
                                                "event_details": null,
                                                "event_trigger_type": "Page Load",
                                                "datalayer_event_name": "formAbandonment"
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
                                                "event_scope": "Multiple",
                                                "event_details": null,
                                                "event_trigger_type": "Page Load",
                                                "datalayer_event_name": "formCompletionTime"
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
                                                "event_scope": "Multiple",
                                                "event_details": null,
                                                "event_trigger_type": "Page Load",
                                                "datalayer_event_name": "formValidationError"
                                            }
                                        ],
                                        "metric_id": 16,
                                        "metric_name": "Validation Errors"
                                    }
                                ],
                                "kpi_name": "Conversion Rate",
                                "dimensions": [
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 50,
                                                "evar_name": "eVar40",
                                                "evar_details": null,
                                                "data_layer_path": []
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 6,
                                                "property_name": "prop49",
                                                "property_details": null
                                            }
                                        ],
                                        "dimension_id": 6,
                                        "dimension_name": "Form Name",
                                        "dimension_details": null
                                    },
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 2,
                                                "evar_name": "eVar41",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "form.category"
                                                ]
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 7,
                                                "property_name": "prop50",
                                                "property_details": null
                                            }
                                        ],
                                        "dimension_id": 7,
                                        "dimension_name": "Form Category",
                                        "dimension_details": null
                                    },
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 3,
                                                "evar_name": "eVar42",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "form.applicationStatus"
                                                ]
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 8,
                                                "property_name": "prop51",
                                                "property_details": null
                                            }
                                        ],
                                        "dimension_id": 8,
                                        "dimension_name": "Application Status",
                                        "dimension_details": null
                                    },
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 4,
                                                "evar_name": "eVar43",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "form.fieldAbandonment"
                                                ]
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 9,
                                                "property_name": "prop52",
                                                "property_details": null
                                            }
                                        ],
                                        "dimension_id": 9,
                                        "dimension_name": "Field Abandonment",
                                        "dimension_details": null
                                    },
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 7,
                                                "evar_name": "eVar46",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "form.validationError"
                                                ]
                                            }
                                        ],
                                        "properties": [
                                            {
                                                "property_id": 10,
                                                "property_name": "prop53",
                                                "property_details": null
                                            }
                                        ],
                                        "dimension_id": 10,
                                        "dimension_name": "Validation Error Name with Field Name",
                                        "dimension_details": null
                                    }
                                ]
                            }
                        ],
                        "kpi_category_id": 2,
                        "kpi_category_name": "Conversion"
                    }
                ]
            },
            {
                "goal_id": 10,
                "goal_name": "Increase user engagement with specific calls-to-action (CTAs) to drive conversions and revenue",
                "kpi_categories": [
                    {
                        "kpis": [
                            {
                                "kpi_id": 13,
                                "metrics": [
                                    {
                                        "events": [
                                            {
                                                "event_id": 34,
                                                "event_name": "event20",
                                                "event_scope": "Global",
                                                "event_details": null,
                                                "event_trigger_type": "Pageload",
                                                "datalayer_event_name": "internalcampaignClick"
                                            }
                                        ],
                                        "metric_id": 27,
                                        "metric_name": "Internal Campaign Click"
                                    }
                                ],
                                "kpi_name": "Click-Through Rate (CTR)",
                                "dimensions": [
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 30,
                                                "evar_name": "eVar20",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "internalCampaign.category"
                                                ]
                                            }
                                        ],
                                        "properties": [],
                                        "dimension_id": 17,
                                        "dimension_name": "Internal Campaign Category",
                                        "dimension_details": null
                                    },
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 31,
                                                "evar_name": "eVar21",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "internalCampaign.title"
                                                ]
                                            }
                                        ],
                                        "properties": [],
                                        "dimension_id": 18,
                                        "dimension_name": "Internal Campaign Title",
                                        "dimension_details": null
                                    },
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 32,
                                                "evar_name": "eVar22",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "internalCampaign.ctatext"
                                                ]
                                            }
                                        ],
                                        "properties": [],
                                        "dimension_id": 19,
                                        "dimension_name": "Internal Campaign CTA Text",
                                        "dimension_details": null
                                    },
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 33,
                                                "evar_name": "eVar23",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "internalCampaign.slot"
                                                ]
                                            }
                                        ],
                                        "properties": [],
                                        "dimension_id": 20,
                                        "dimension_name": "Internal Campaign Slot",
                                        "dimension_details": null
                                    }
                                ]
                            }
                        ],
                        "kpi_category_id": 3,
                        "kpi_category_name": "Traffic and Engagement"
                    }
                ]
            },
            {
                "goal_id": 13,
                "goal_name": "Ensure that users can efficiently find relavant information through the internal search function and better engagement with the bank's digital offerings",
                "kpi_categories": [
                    {
                        "kpis": [
                            {
                                "kpi_id": 16,
                                "metrics": [
                                    {
                                        "events": [
                                            {
                                                "event_id": 35,
                                                "event_name": "event21",
                                                "event_scope": "Global",
                                                "event_details": null,
                                                "event_trigger_type": "Pageload",
                                                "datalayer_event_name": "searcheswithResult"
                                            }
                                        ],
                                        "metric_id": 31,
                                        "metric_name": "Searches with Result"
                                    },
                                    {
                                        "events": [
                                            {
                                                "event_id": 36,
                                                "event_name": "event22",
                                                "event_scope": "Global",
                                                "event_details": null,
                                                "event_trigger_type": "Pageload",
                                                "datalayer_event_name": "searcheswithoutResult"
                                            }
                                        ],
                                        "metric_id": 32,
                                        "metric_name": "Searches without Result"
                                    },
                                    {
                                        "events": [
                                            {
                                                "event_id": 37,
                                                "event_name": "event23",
                                                "event_scope": "Global",
                                                "event_details": null,
                                                "event_trigger_type": "Pageload",
                                                "datalayer_event_name": "searchresultClick"
                                            }
                                        ],
                                        "metric_id": 33,
                                        "metric_name": "Search Result Click"
                                    }
                                ],
                                "kpi_name": "Internal Search",
                                "dimensions": [
                                    {
                                        "evars": [
                                            {
                                                "evar_id": 10,
                                                "evar_name": "eVar50",
                                                "evar_details": null,
                                                "data_layer_path": [
                                                    "searches.withResult"
                                                ]
                                            }
                                        ],
                                        "properties": [],
                                        "dimension_id": 21,
                                        "dimension_name": "Search Keyword",
                                        "dimension_details": null
                                    }
                                ]
                            }
                        ],
                        "kpi_category_id": 3,
                        "kpi_category_name": "Traffic and Engagement"
                    }
                ]
            }
        ],
        "project_title": "Kotak Project",
        "project_domain": "kotak.bank.in/en/home.html",
        "project_details": null,
        "project_platform": "Web"
    },
    "goals": [],
    "project_details": null
}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = {
    "client_secret": "p8e-gFEJ3oP4Rcr4YnkYwMI3usR1BxG-fQDB",
    "api_key": "e6658088e43947e1a735fb03d55a22bc",
    "ims_org": "71A2F92C57DB73627F000101@AdobeOrg",
    "technical_account_id": "COb1810b6d6b6e44b396ec27f59817a292",
    "ims": "ims-na1.adobelogin.com",
    "scopes": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
    "company_id": "COb1810b6d6b6e44b396ec27f59817a292"
}

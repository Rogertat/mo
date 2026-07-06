import json
from types import SimpleNamespace

from services.launch_auto_heal.core.history import append_adobe_heal_history
from services.adobe_rollback_service import find_adobe_config_by_implementation_id


class _FakeSession:
    def __init__(self, configs):
        self._configs = list(configs)

    def exec(self, _query):
        return SimpleNamespace(
            first=lambda: None,
            all=lambda: self._configs,
        )


def test_find_adobe_config_by_implementation_id_from_heal_history():
    config = SimpleNamespace(
        id=7,
        implementation_id="other_impl",
        auto_tag_schema_details=json.dumps(
            {
                "adobe_heal_history": [
                    {
                        "implementation_id": "adobe_impl_7_1710000000",
                        "heal_manifest": {
                            "heal_context": {"row_keys": ["key1"]},
                            "created": {"rules": [], "data_elements": []},
                        },
                    }
                ]
            }
        ),
    )
    db = _FakeSession([config])
    found = find_adobe_config_by_implementation_id(db, "adobe_impl_7_1710000000")
    assert found is config

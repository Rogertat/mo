// Tag Scan GTM parser fixture — simplified public container fragment
(function () {
  var data = {
    "resource": {
      "version": "42",
      "macros": [
        {
          "function": "__e",
          "vtp_eventName": "pageLoad",
          "macro_id": 1
        },
        {
          "function": "__v",
          "vtp_name": "Click Element",
          "vtp_variableType": "DOM Element",
          "macro_id": 2
        }
      ],
      "tags": [
        {
          "function": "__gaawe",
          "tag_id": 10,
          "vtp_eventName": "pageLoad",
          "vtp_measurementIdOverride": "G-DEMO123",
          "once_on_load": true
        },
        {
          "function": "__gaawe",
          "tag_id": 11,
          "vtp_eventName": "signup_click",
          "vtp_measurementIdOverride": "G-DEMO123"
        },
        {
          "function": "__html",
          "tag_id": 12,
          "vtp_html": "/* opaque custom html tag body */"
        }
      ],
      "predicates": [
        {
          "function": "_eq",
          "arg0": ["macro", 1],
          "arg1": "pageLoad",
          "predicate_id": 1
        },
        {
          "function": "_cn",
          "arg0": ["macro", 2],
          "arg1": "signup",
          "predicate_id": 2
        }
      ],
      "rules": [[10, 1, 0], [11, 2, 0]]
    }
  };
  return data;
})();

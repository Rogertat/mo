import json
from collections import defaultdict

with open("E:\\Xerago programmes\\xdr_json\\xdr_json\\xdr_output.json", "r", encoding="utf-8") as xdr_output:
    xdr_coredbs = json.load(xdr_output)
with open("E:\\Xerago programmes\\xdr_json\\xdr_json\\xdr.json","r",encoding="utf-8") as d_layer:
    xdr_datas_layer=json.load(d_layer)
with open("E:\\Xerago programmes\\xdr_json\\xdr_json\\xdr_grouped_output.json","r",encoding="utf-8") as web:
    web_data_layers=json.load(web)

negative_log=[]
for key, value in web_data_layers.items():
       
    if value["formtype"][0]["Form"] =="Yes":
        
        if "form load" in str(value["console_data"]).lower():
            for console_data_value in value["console_data"]:
                if console_data_value["event"] =="Form Load":
                    if "form load" in str(xdr_datas_layer).lower():
                        
                        for xdr_data_vaue in xdr_datas_layer:
                            if xdr_data_vaue["label"] == console_data_value["event"]:
                                form_load_dimension=xdr_data_vaue["form"]
                               
                                if all(str(key).lower() in str(form_load_dimension).lower() for key in console_data_value["form"].keys()):
                                    print("all dimension present")
                                    if all(str(value).strip() != "" for value in console_data_value["form"].values()):
                                        for xdr_coredb_value in xdr_coredbs:
                                            if xdr_coredb_value["Datalayer Trigger"]=="Form Load":
                                                if (xdr_coredb_value["Event"]) in value["event_name_tracking"]:
                                                    pass
                                                else:
                                                    data={"url":key,"issue":f"Event name is missing for {console_data_value['event']}"}
                                                    negative_log.append(data)

                                    else:
                                        data={"url":key,"issue":f"Dimension values is missing for {console_data_value['event']}"} 
                                        negative_log.append(data) 
                                else:
                                    data={"url":key,"issue":f"Dimension is missing in {console_data_value['event']}"}
                                    negative_log.append(data)
                             
                                        
                                         
                            
                    
        else:
            data={"url":key,"issue":"Formload is missing since it is form page"}    
            negative_log.append(data)

        if "form start" in str(value["console_data"]).lower(): 
            for console_data_value in value["console_data"]:
                if console_data_value["event"] =="Form Start":
                    if "form start" in str(xdr_datas_layer).lower():
                        for xdr_data_vaue in xdr_datas_layer:
                            if xdr_data_vaue["label"] == console_data_value["event"]:
                                form_load_dimension=xdr_data_vaue["form"]
                                if all(str(key).lower() in str(form_load_dimension).lower() for key in console_data_value["form"].keys()):
                                    if all(str(value).strip() != "" for value in console_data_value["form"].values()):
                                        for xdr_coredb_value in xdr_coredbs:
                                            if xdr_coredb_value["Datalayer Trigger"]=="Form Start":
                                                print(xdr_coredb_value["Event"])
                                                if (xdr_coredb_value["Event"]) in value["event_name_tracking"]:
                                                    pass    
                                                else:
                                                    data={"url":key,"issue":f"Event name is missing for {console_data_value['event']}"}
                                                    negative_log.append(data)                           
                                    else:
                                        data={"url":key,"issue":f"Dimension values is missing for {console_data_value['event']}"} 
                                        negative_log.append(data)
                                else:
                                    data={"url":key,"issue":f"Dimension is missing in {console_data_value['event']}"}
                                    negative_log.append(data)
        else:
            data={"url":key,"issue":"Formstart is missing since it is form page"}    
            negative_log.append(data)
    
    if "internal_campaign_clicks" in str(value):

        # for internal_click in value["internal_campaign_clicks"]:
        #     print(internal_click)
        for xdr_data_vaue in xdr_datas_layer:
            if xdr_data_vaue["label"]=="Internal Campaign Clicks":
                xdr_cta_dimension=xdr_data_vaue["CTA"]
                print(xdr_cta_dimension)
                for internal_click in value["internal_campaign_clicks"]:
                    
                    if all(str(key).lower() in str(xdr_cta_dimension).lower() for key in internal_click.keys() if key != "href"):
                        
                        if all(str(value).strip() != "" for key, value in internal_click.items() if key != "href"):
                            for xdr_coredb_value in xdr_coredbs:
                                if xdr_coredb_value["Datalayer Trigger"]=="Internal Campaign Click":
                                    # print(value["event_name_tracking"])
                                    # print(xdr_coredb_value["Event"])
                                    if (xdr_coredb_value["Event"]) in value["event_name_tracking"]:
                                        
                                        pass   
                                    else:
                                        data={"url":key,"issue":f"Event name is missing for CTA:{str(internal_click)}"}
                                        negative_log.append(data) 
                        else:
                            data={"url":key,"issue":f"Dimension values is missing for {str(internal_click)}"} 
                            negative_log.append(data)                        
                    else:
                        data={"url":key,"issue":f"Dimension is missing in {str(internal_click)}"}
                        negative_log.append(data)        

                   

           
    if "no_interaction_clicks" in str(value):
        href=[]
        for no_click in value["no_interaction_clicks"]:
            href.append(no_click["href"])
        data={"url":key,"issue":f"No Button interaction for these links{str(list(set(href)))} form the url"} 
        negative_log.append(data)   

    if "page load" in str(value["console_data"]).lower():
        for console_data_value in value["console_data"]:
            if console_data_value["event"] =="Page Load":
                if "page load" in str(xdr_datas_layer).lower():
                    for xdr_data_vaue in xdr_datas_layer:
                        if xdr_data_vaue["label"] == console_data_value["event"]:
                            page_load_dimension=xdr_data_vaue["pageInfo"]
                            
                            if all(str(key).lower() in str(page_load_dimension).lower() for key in console_data_value["pageInfo"].keys()):
                                if all(value not in [None, "", " "]  for value in console_data_value["pageInfo"].values()):
                                    print(console_data_value["pageInfo"])
                                    for xdr_coredb_value in xdr_coredbs:
                                        if xdr_coredb_value["Datalayer Trigger"]=="Page Load":
                                            if (xdr_coredb_value["Event"]) in value["event_name_tracking"]:
                                                pass
                                            else:
                                                data={"url":key,"issue":f"Event name is missing for {console_data_value['event']}"}
                                                negative_log.append(data)
                                else:
                                    print(console_data_value["pageInfo"])
                                    data={"url":key,"issue":f"Dimension values is missing for {str(console_data_value['pageInfo'])}"}
                                    negative_log.append(data)
                            else:
                                data={"url":key,"issue":f"Dimension is missing in {console_data_value['event']}"} 
                                negative_log.append(data)          
    else:
        data={"url":key,"issue":"Page Load is missing "}    
        negative_log.append(data)                            
                                
                           
           
        
print(negative_log)
grouped_data = defaultdict(list)

for item in negative_log:
    grouped_data[item['url']].append({'issue': item['issue']})

# Convert to normal dict and write to JSON
grouped_output = dict(grouped_data)

with open("E:\\Xerago programmes\\xdr_json\\xdr_json\\Error_log1.json", "w", encoding="utf-8") as f:
    json.dump(grouped_output, f, indent=2, ensure_ascii=False)

print("✅ Grouped data saved to Error_log1.json")
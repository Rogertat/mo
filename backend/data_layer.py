from xrapper_module import xrapper
from playwright.sync_api import sync_playwright,Page,Playwright
from collections import defaultdict
import json
import time as t
from urllib.parse import urlparse, parse_qs
# main.py

console=[]

url_url=""

def intraction_click(intraction_element,context):
    context.on("request", capture_adobe_request)
    with context.expect_page(timeout=5000) as new_tab_info:
        intraction_element.click(modifiers=["Control"],timeout=10000, force=True)
    t.sleep(3)
    
    new_tab = new_tab_info.value
   
    new_tab.wait_for_load_state()   
    t.sleep(2) 
    page_url = new_tab.url
    
    adobe_data_layer = new_tab.evaluate("() => window.adobeDataLayer")
    new_tab.close()
    return adobe_data_layer

def interaction(page,button_count,context):
    for i in range(1,button_count):
        intraction_element=page.locator("button,a").nth(i)
        href = intraction_element.get_attribute("href")
        if href is not None and href != "#":
           if all(x not in str(href) for x in ["facebook", "instagram", "youtube","twitter","x"]):
                if intraction_element.is_visible() and  intraction_element.is_enabled():
                    logs= intraction_click(intraction_element,context)
                    if logs:
                       
                        if "Internal Campaign Clicks" in str(logs):
                            for log in logs:
                               
                                if log["event"]=="Internal Campaign Clicks":
                                    print(log)
                                    data={"url":url,"button_clicks":{"data":log,"href":href}}
                                    console.append(data)
                        else:
                            data={"url":url,"button_clicks":{"data":"No interaction event","href":href}}
                            console.append(data)
                            



def log_adobe_request(request):
    url1 = request.url
   
    if "/ss" in url1 or "omtrdc.net" in url1 or "metrics.adobe.com" in url1 or "adobedc.net" in url1:
        parsed = urlparse(url1)
        query = parse_qs(parsed.query)
        events = query.get("events", [""])[0]
       
        event1=[]
        try:
            events = str(events).split(",")  # Split the string into a list
            
            for i in events:
                #
                event1.append(i)
                
        except Exception as e:
        
           
            event1.append(events)

        data={"url":url_url,"event_name_tracking":{"event":list(set(event1))}}
        console.append(data)


def capture_adobe_request(request):
        url1 = request.url
      
        if "ss" in url1 or "omtrdc.net" in url1 or "metrics.adobe.com" in url1 or "adobedc.net" in url1:
           
            parsed = urlparse(url1)
            query = parse_qs(parsed.query)
            events = query.get("events", [""])[0]
         
            event1=[]
            try:
                events = str(events).split(",")  # Split the string into a list
                
                for i in events:
                    #
                    event1.append(i)
                    
            except Exception as e:
            
            
                event1.append(events)

            data={"url":url_url,"event_name_tracking":{"event":list(set(event1))}}
            console.append(data)

def form_validation(page,form_count):
        context.on("request", capture_adobe_request) 
        for i in range(form_count):
            
            t.sleep(3)
            form_tag=page.locator("input").nth(i)
            if form_tag.is_visible():
                form_tag.click()

if __name__ == "__main__":
    print("Script Started")
    xr = xrapper(base_url="https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/")
    url_list=xr.run("https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/index.html")
    print(url_list)
    for url in url_list:
        print(url)
        url_url=url
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context()
            page = context.new_page()
            events=page.on("request", log_adobe_request)
            
            page.goto(url)
            
            page.wait_for_load_state("load")
            inputs = page.locator("input")
            form_count = inputs.count()
            input_count=0
            for i in range(form_count):
                input_tag=page.locator("input").nth(i)
                if input_tag.is_visible():
                    input_count=input_count+1
            if input_count>=2:
                form_validation(page,input_count)
                data={"url":url,
                    "formtype":{"Form":"Yes"}}
                console.append(data)
            else:
                data={"url":url,
                    "formtype":{"Form":"No"}}
                console.append(data)

            button_count=page.locator("button,a").count()    
            if button_count !=0 :
                log=interaction(page,button_count,context)
             
            demo = page.evaluate("window.adobeDataLayer")
            data={"url":url,"console_data":demo}  
            console.append(data)
            browser.close()       
            

grouped = defaultdict(lambda: defaultdict(list))



for entry in console:
    url = entry['url']
    for key, value in entry.items():
        if key == "url":
            continue

        if key == "event_name_tracking":
            grouped[url]["event_name_tracking"].extend(value.get("event", []))
        
        elif key == "formtype":
            grouped[url]["formtype"].append(value)
        
        elif key == "console_data":
            grouped[url]["console_data"].extend(value)
        
        elif key == "button_clicks":
            data = value["data"]
            print(data)
            if isinstance(data, dict) and data.get("event") == "Internal Campaign Clicks":
                cta_data = {}
                for key, val in data.get("CTA", {}).items():
                    if isinstance(val, str):
                        cta_data[key] = val.strip()
                    else:
                        cta_data[key] = val
                cta_data["href"] = value.get("href", "")
                grouped[url]["internal_campaign_clicks"].append(cta_data)            
               
            elif data == "No interaction event":
                grouped[url]["no_interaction_clicks"].append({
                    "href": value["href"]
                })
            else:
                grouped[url]["internal_campaign_clicks"].append(value["data"])

# Optional: remove duplicate events
for url in grouped:
    if "event_name_tracking" in grouped[url]:
        grouped[url]["event_name_tracking"] = list(set(grouped[url]["event_name_tracking"]))
final_output = {url: dict(grouped[url]) for url in grouped}
# Pretty print
output_file = "E:\\Xerago programmes\\xdr_json\\xdr_json\\xdr_grouped_output.json"
with open(output_file, "w", encoding="utf-8") as f:
    json.dump(final_output, f, indent=2, ensure_ascii=False)
      

import time as t
from playwright.sync_api import sync_playwright,Page,Playwright


class xrapper:
    def __init__(self, base_url):
        self.base_url = base_url
        self.collected_urls = []

    def extract_links(self,entry_url):
        urls=[]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context()
            page = context.new_page()
            page.goto(entry_url)
            url_count = page.locator("a").count()
            for i in range(url_count):
                a_tag = page.locator("a").nth(i)
                if a_tag.is_visible():
                    href = a_tag.get_attribute("href")
                    if href and "https" not in href and "#" not in href:
                        if "index" not in str(href):
                            
                            full_url=f"{self.base_url}{href}"
                            urls.append(full_url)
            browser.close()
        self.collected_urls = list(set(urls))  
        return self.collected_urls  





    



    


    def run(self,entry_url):
        urls=self.extract_links(entry_url)
        return urls

   
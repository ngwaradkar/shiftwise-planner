"""Generate PDF from the project logic HTML using Selenium + Chrome."""
import subprocess
import sys
import json
import base64
import os

# Try selenium approach with Chrome DevTools Protocol
try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "selenium", "--quiet"])
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "project_logic.html")
pdf_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ShiftWise_Planner_Logic.pdf")

# Setup headless Chrome
options = Options()
options.add_argument("--headless=new")
options.add_argument("--disable-gpu")
options.add_argument("--no-sandbox")
options.add_argument("--disable-dev-shm-usage")

print("Starting Chrome...")
driver = webdriver.Chrome(options=options)

try:
    file_url = "file:///" + html_path.replace("\\", "/")
    print(f"Loading: {file_url}")
    driver.get(file_url)
    
    import time
    time.sleep(3)  # Let fonts load
    
    # Use Chrome DevTools Protocol to print to PDF
    print("Generating PDF...")
    result = driver.execute_cdp_cmd("Page.printToPDF", {
        "printBackground": True,
        "landscape": False,
        "paperWidth": 8.27,   # A4
        "paperHeight": 11.69, # A4
        "marginTop": 0.4,
        "marginBottom": 0.4,
        "marginLeft": 0.4,
        "marginRight": 0.4,
        "scale": 0.85,
    })
    
    pdf_data = base64.b64decode(result['data'])
    
    with open(pdf_path, 'wb') as f:
        f.write(pdf_data)
    
    print(f"PDF saved successfully: {pdf_path}")
    print(f"File size: {os.path.getsize(pdf_path) / 1024:.1f} KB")
    
finally:
    driver.quit()
    print("Done.")

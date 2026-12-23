"""Download the resumes of applicants to a LinkedIn job post you manage.

Settings are read from a .env file next to this script. See .env.example.
"""
import hashlib
import os
import sys
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from dotenv import load_dotenv
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

APPLICANTS_PER_PAGE = 30  # Adjust if LinkedIn's pagination differs
LOGIN_TIMEOUT = 300  # seconds
DOWNLOAD_TIMEOUT = 30  # seconds

# Both defaults are outside the project folder, so they can't be committed.
DEFAULT_PROFILE_PATH = "~/.linkedin-resume-downloader/chrome-profile"
DEFAULT_DOWNLOAD_FOLDER = "~/Downloads/linkedin-resumes"

RESUME_BUTTON = (By.CSS_SELECTOR, 'a[aria-label="View resume"]')
DOWNLOAD_BUTTON = (
    By.XPATH,
    "//dialog[@data-testid='dialog']//button[.//span[normalize-space()='Download']]",
)
DISMISS_BUTTON = (
    By.XPATH, "//dialog[@data-testid='dialog']//button[@aria-label='Dismiss']")
OPEN_DIALOG = (By.CSS_SELECTOR, "dialog[data-testid='dialog'][open]")

# Files Chrome is still writing.
PARTIAL_SUFFIXES = {".crdownload", ".tmp"}


def load_config():
    """Return (job_url, profile_path, download_folder) from the environment."""
    load_dotenv(Path(__file__).resolve().parent / ".env")

    job_url = os.getenv("JOB_URL", "").strip()
    if not job_url or "YOUR_JOB_ID" in job_url:
        sys.exit("JOB_URL is not set. Copy .env.example to .env and fill it in.")

    profile = os.getenv("CHROME_PROFILE_PATH", "").strip() or DEFAULT_PROFILE_PATH
    downloads = os.getenv("DOWNLOAD_FOLDER", "").strip() or DEFAULT_DOWNLOAD_FOLDER
    profile_path = Path(profile).expanduser().resolve()
    download_folder = Path(downloads).expanduser().resolve()
    profile_path.mkdir(parents=True, exist_ok=True)
    download_folder.mkdir(parents=True, exist_ok=True)
    return job_url, profile_path, download_folder


def create_driver(profile_path, download_folder):
    options = webdriver.ChromeOptions()
    # Use a dedicated profile: sharing your everyday Chrome profile causes the
    # "DevToolsActivePort" crash.
    options.add_argument(f"--user-data-dir={profile_path}")
    options.add_argument("--profile-directory=Default")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--disable-gpu")
    options.add_experimental_option("prefs", {
        "download.default_directory": str(download_folder),
        "download.prompt_for_download": False,
        # Download PDFs instead of opening them.
        "plugins.always_open_pdf_externally": True,
        # Without this, Chrome can block every download after the first one.
        "profile.default_content_setting_values.automatic_downloads": 1,
    })
    return webdriver.Chrome(options=options)


def ensure_logged_in(driver, timeout=LOGIN_TIMEOUT):
    """Open LinkedIn and wait until you are logged in.

    The profile is persistent, so you only need to log in the first time, and
    occasionally when LinkedIn asks you to verify again.
    """
    driver.get("https://www.linkedin.com/feed/")
    print("If prompted, log in to LinkedIn in the Chrome window that opened.")
    print("The script continues automatically once your feed has loaded.")
    time.sleep(3)
    try:
        WebDriverWait(driver, timeout, poll_frequency=3).until(
            lambda d: urlparse(d.current_url).path.startswith("/feed"))
    except TimeoutException:
        sys.exit(f"Not logged in after {timeout} seconds. Run the script again.")
    print("Logged in.")


def wait_for_download(folder, before, timeout=DOWNLOAD_TIMEOUT):
    """Return the finished file that is in folder but not in before.

    before is the set of file names present before the download was started.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        new = [p for p in folder.iterdir() if p.name not in before]
        finished = [p for p in new if p.suffix.lower() not in PARTIAL_SUFFIXES]
        if finished and len(finished) == len(new):
            return finished[0]
        time.sleep(0.5)
    raise TimeoutError(f"no finished download after {timeout} seconds")


def close_dialog(driver):
    """Close the resume viewer if it is open, and wait for it to disappear."""
    try:
        dismiss = driver.find_elements(*DISMISS_BUTTON)
        if dismiss:
            driver.execute_script("arguments[0].click();", dismiss[0])
        else:
            driver.switch_to.active_element.send_keys(Keys.ESCAPE)
        WebDriverWait(driver, 5).until_not(
            lambda d: d.find_elements(*OPEN_DIALOG))
    except Exception as e:
        print(f"  Could not close the resume viewer: {type(e).__name__}")


def page_url(job_url, page):
    """Return the applicants URL for a zero-based page number."""
    parts = urlparse(job_url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "start"]
    if page:
        query.append(("start", str(page * APPLICANTS_PER_PAGE)))
    return urlunparse(parts._replace(query=urlencode(query)))


def download_resume(driver, wait, index, folder):
    """Open the resume at index on the current page and download it."""
    # Find the buttons again each time: closing the viewer re-renders the list.
    button = driver.find_elements(*RESUME_BUTTON)[index]
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", button)
    time.sleep(0.5)
    # A JS click works even when another element overlaps the button.
    driver.execute_script("arguments[0].click();", button)

    download = wait.until(EC.presence_of_element_located(DOWNLOAD_BUTTON))
    time.sleep(0.5)
    before = {p.name for p in folder.iterdir()}
    driver.execute_script("arguments[0].click();", download)
    return wait_for_download(folder, before)


def scrape_resumes(driver, job_url, folder):
    """Download every resume and return how many files were downloaded."""
    wait = WebDriverWait(driver, 15)
    seen = set()  # hashes of the files downloaded in this run
    total = 0
    page = 0
    while True:
        driver.get(page_url(job_url, page))
        try:
            wait.until(EC.presence_of_element_located(RESUME_BUTTON))
        except TimeoutException:
            print(f"No resumes found on page {page + 1}. Stopping.")
            break
        time.sleep(2)

        count = len(driver.find_elements(*RESUME_BUTTON))
        print(f"\nPage {page + 1}: found {count} resumes.")

        new_on_page = 0
        for i in range(count):
            try:
                path = download_resume(driver, wait, i, folder)
                total += 1
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest not in seen:
                    seen.add(digest)
                    new_on_page += 1
                print(f"  [{total}] downloaded resume {i + 1} of {count}")
            except Exception as e:
                print(f"  Skipped resume {i + 1}: {type(e).__name__}: {e}")
            finally:
                close_dialog(driver)
            time.sleep(1)

        # LinkedIn may show the same applicants again past the last page.
        if new_on_page == 0:
            print("No new resumes on this page. Stopping.")
            break
        page += 1
    return total


def main():
    job_url, profile_path, download_folder = load_config()
    driver = create_driver(profile_path, download_folder)
    try:
        ensure_logged_in(driver)
        total = scrape_resumes(driver, job_url, download_folder)
        print(f"\nFinished. Downloaded {total} file(s) to {download_folder}")
    finally:
        driver.quit()


if __name__ == "__main__":
    main()

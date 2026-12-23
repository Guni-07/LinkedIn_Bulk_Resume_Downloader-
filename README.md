# LinkedIn Resume Downloader

A Python and Selenium script that downloads the resumes of everyone who applied to a LinkedIn job post you manage, instead of opening them one at a time.

> **Before you use this:** LinkedIn's User Agreement prohibits scraping and automated access, so running this script could get your account restricted. It is shared for educational purposes. Use it at your own risk, and only with job posts you manage.

## Requirements

- Python 3.9 or later
- Google Chrome
- A LinkedIn account with access to the job post's applicants

You don't need to install ChromeDriver. Selenium downloads the right version.

## Setup

1. Install the dependencies:

   ```
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to a new file called `.env`.

3. Open your job post's applicants page on LinkedIn, copy its URL, and set it as `JOB_URL` in `.env`:

   | Setting | Required | Default |
   | --- | --- | --- |
   | `JOB_URL` | Yes | None |
   | `CHROME_PROFILE_PATH` | No | `~/.linkedin-resume-downloader/chrome-profile` |
   | `DOWNLOAD_FOLDER` | No | `~/Downloads/linkedin-resumes` |

## Usage

```
python scraper.py
```

A Chrome window opens. The first time, log in to LinkedIn there within 5 minutes. The script then goes through each page of applicants and downloads their resumes. Your login is kept in the script's own Chrome profile for later runs.

## Limitations

- It relies on LinkedIn's current page layout and English button labels, so it can stop working when LinkedIn changes them.
- It assumes 30 applicants per page. If yours differs, change `APPLICANTS_PER_PAGE` in `scraper.py`.
- It doesn't remember earlier runs, so running it again downloads the same resumes again.

## Privacy

Resumes contain personal data. Store them securely, delete them when you no longer need them, and follow the privacy laws that apply to you. Never commit resumes, your `.env` file or the Chrome profile, which holds your logged-in LinkedIn session.

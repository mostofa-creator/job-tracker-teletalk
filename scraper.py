#!/usr/bin/env python3
"""Collect publicly visible Alljobs by Teletalk listings and notices.

Runs gently (hourly by GitHub Actions). It checks robots.txt before requesting
site pages, uses a descriptive User-Agent, and avoids login/application endpoints.
This is a best-effort HTML parser, not an official Teletalk API.
"""
from __future__ import annotations
import json, re, sys, time
from datetime import datetime, date, timezone
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

BASE = 'https://alljobs.teletalk.com.bd'
UA = 'JobTrackerCircularCollector/1.0 (public listing index; contact: repository maintainer)'
HEADERS = {'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml'}
TIMEOUT = 25
DELAY = 1.2
OUT = 'data/jobs.json'

session = requests.Session()
session.headers.update(HEADERS)
_ROBOTS_PARSER = None
_ROBOTS_CHECKED = False


def allowed_by_robots(url: str) -> bool:
    global _ROBOTS_PARSER, _ROBOTS_CHECKED
    if not _ROBOTS_CHECKED:
        robots_url = urljoin(BASE, '/robots.txt')
        rp = RobotFileParser()
        rp.set_url(robots_url)
        try:
            response = session.get(robots_url, timeout=TIMEOUT)
            if response.status_code == 200:
                rp.parse(response.text.splitlines())
                _ROBOTS_PARSER = rp
            elif response.status_code == 404:
                print('robots.txt returned 404; no robots rules were published at this path.')
                _ROBOTS_PARSER = None
            else:
                print(f'Cannot verify robots.txt (HTTP {response.status_code}); stopping safely.')
                return False
            _ROBOTS_CHECKED = True
        except requests.RequestException as exc:
            print(f'Cannot read robots.txt ({exc}); stopping safely.')
            return False
    if _ROBOTS_PARSER is None:
        return True
    ok = _ROBOTS_PARSER.can_fetch(UA, url)
    if not ok:
        print(f'robots.txt disallows: {url}')
    return ok


def get_soup(url: str):
    if urlparse(url).netloc != urlparse(BASE).netloc:
        return None
    if not allowed_by_robots(url):
        return None
    try:
        r = session.get(url, timeout=TIMEOUT)
        r.raise_for_status()
        time.sleep(DELAY)
        return BeautifulSoup(r.text, 'html.parser')
    except requests.RequestException as exc:
        print(f'Fetch failed: {url}: {exc}')
        return None


def clean(s: str) -> str:
    return re.sub(r'\s+', ' ', s or '').strip()


def date_from_text(text: str, pattern: str):
    m = re.search(pattern, text, re.I)
    if not m:
        return ''
    value = m.group(1)
    for fmt in ('%Y-%m-%d', '%Y-%m-%d %I:%M %p', '%Y-%m-%d %H:%M'):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return value[:10] if re.match(r'\d{4}-\d{2}-\d{2}', value) else ''


def absolute(href: str) -> str:
    return urljoin(BASE, href)


def extract_job_details(url: str, card_text: str, job_code: str):
    soup = get_soup(url)
    text = clean(soup.get_text(' ', strip=True)) if soup else card_text
    title = ''
    org = ''
    if soup:
        # Prefer headings that describe the position; page title often includes the portal name.
        for h in soup.select('h1, h2, h3'):
            candidate = clean(h.get_text(' ', strip=True))
            if candidate and not any(x in candidate.lower() for x in ('government jobs', 'alljobs', 'details')):
                title = candidate
                break
        title_tag = soup.find('title')
        if not title and title_tag:
            title = clean(title_tag.get_text()).split('|')[0]
        # The organization is generally shown near the job title and/or in the breadcrumb.
        for node in soup.select('h4, h5, .organization, .org-name'):
            candidate = clean(node.get_text(' ', strip=True))
            if candidate and candidate != title:
                org = candidate
                break
    if not title:
        title = clean(card_text.split(job_code)[0])[:120] or 'পদের নাম পাওয়া যায়নি'
    if not org:
        m = re.search(r'([A-Z][A-Z0-9]{2,})', card_text)
        org = m.group(1) if m else 'প্রতিষ্ঠানের নাম বিস্তারিত পেজে দেখুন'
    vacancies = ''
    m = re.search(r'(?:vacanc(?:y|ies)|openings?)\s*[:：]?\s*(\d+)', text, re.I)
    if m:
        vacancies = m.group(1)
    start_date = date_from_text(text, r'Application Start Date\s*[:：]?\s*(\d{4}-\d{2}-\d{2})')
    end_date = date_from_text(text, r'(?:Application End Date|Application Deadline)\s*[:：]?\s*(\d{4}-\d{2}-\d{2})')
    posted_date = date_from_text(card_text, r'(\d{4}-\d{2}-\d{2})')
    apply_url = ''
    if soup:
        for a in soup.find_all('a', href=True):
            href = absolute(a['href'])
            if 'teletalk.com.bd' in urlparse(href).netloc and urlparse(href).netloc != urlparse(BASE).netloc:
                apply_url = href
                break
    if not apply_url:
        m = re.search(r'https?://[\w.-]+\.teletalk\.com\.bd[^\s]*', text)
        if m:
            apply_url = m.group(0).rstrip('.,)')
    status = 'active'
    if end_date:
        try:
            if date.fromisoformat(end_date) < datetime.now(timezone.utc).date():
                status = 'archived'
        except ValueError:
            pass
    elif re.search(r'\bstatus\s*:\s*(closed|expired)', text, re.I):
        status = 'archived'
    return {
        'id': job_code or url,
        'source': 'teletalk', 'title': title, 'org': org,
        'job_code': job_code, 'vacancies': vacancies,
        'posted_date': posted_date, 'start_date': start_date,
        'end_date': end_date, 'status': status,
        'detail_url': url, 'apply_url': apply_url,
        'summary': ''
    }


def collect_jobs():
    # This public search page is indexed by the portal and exposes individual job detail links.
    listing_urls = [
        BASE + '/jobs?keyword=&orgid=1&posted=YES',
        BASE + '/jobs?keyword=&orgid=1',
    ]
    found = {}
    for listing_url in listing_urls:
        soup = get_soup(listing_url)
        if not soup:
            continue
        for a in soup.find_all('a', href=True):
            href = a['href']
            if '/jobs/government/' not in href:
                continue
            detail_url = absolute(href)
            if urlparse(detail_url).netloc != urlparse(BASE).netloc:
                continue
            container = a
            for _ in range(4):
                if container.parent:
                    container = container.parent
            card_text = clean(container.get_text(' ', strip=True))
            m = re.search(r'GJOB\d+', card_text + ' ' + href, re.I)
            code = m.group(0).upper() if m else detail_url
            if code not in found:
                found[code] = (detail_url, card_text, code)
    jobs = []
    for detail_url, card_text, code in found.values():
        jobs.append(extract_job_details(detail_url, card_text, code))
    return jobs


def collect_notices(path: str, category: str):
    url = BASE + path
    soup = get_soup(url)
    if not soup:
        return []
    results = {}
    for a in soup.find_all('a', href=True):
        href = a['href']
        if path not in href:
            continue
        detail_url = absolute(href)
        if detail_url.rstrip('/') == url.rstrip('/'):
            continue
        text = clean(a.get_text(' ', strip=True))
        parent = a
        for _ in range(3):
            if parent.parent:
                parent = parent.parent
        card_text = clean(parent.get_text(' ', strip=True))
        title = ''
        for heading in parent.select('h1, h2, h3, h4, strong'):
            candidate = clean(heading.get_text(' ', strip=True))
            if len(candidate) >= 8:
                title = candidate
                break
        title = title or text or card_text[:220]
        if len(title) < 4:
            continue
        m = re.search(r'/(?:general-notices|exam-notices)/(\d+)', href)
        notice_id = m.group(1) if m else detail_url
        pub = date_from_text(card_text, r'(\d{4}-\d{2}-\d{2})')
        results[notice_id] = {
            'id': 'notice-' + str(notice_id), 'source': 'teletalk',
            'category': category, 'title': title, 'published_date': pub,
            'url': detail_url, 'summary': card_text[:500]
        }
    return list(results.values())


def main():
    print('Collecting public Teletalk job listings and notices...')
    jobs = collect_jobs()
    general = collect_notices('/general-notices', 'general')
    exams = collect_notices('/exam-notices', 'exam')
    # Preserve any previously collected records if a temporary fetch fails.
    old = {'jobs': [], 'notices': []}
    try:
        with open(OUT, encoding='utf-8') as f:
            old = json.load(f)
    except (OSError, json.JSONDecodeError):
        pass
    if not jobs:
        jobs = old.get('jobs', [])
        print('Warning: no job cards parsed; preserving previous job data.')
    if not general and not exams:
        old_notices = old.get('notices', [])
        general = [n for n in old_notices if n.get('category') == 'general']
        exams = [n for n in old_notices if n.get('category') == 'exam']
        print('Warning: no notice cards parsed; preserving previous notice data.')
    # Merge with previous records so closed jobs and old notices remain in the archive.
    job_map = {str(x.get('id')): x for x in old.get('jobs', [])}
    job_map.update({str(x.get('id')): x for x in jobs})
    # Re-evaluate previously collected jobs so expired listings move to Archive
    # even if the portal removes them from its active search results.
    today = datetime.now(timezone.utc).date()
    for item in job_map.values():
        end_value = item.get('end_date') or ''
        try:
            if end_value and date.fromisoformat(end_value) < today:
                item['status'] = 'archived'
        except ValueError:
            pass
    notice_map = {str(x.get('id')): x for x in old.get('notices', [])}
    notice_map.update({str(x.get('id')): x for x in general + exams})
    payload = {
        'schema_version': 1,
        'source': BASE,
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'collector': 'Job Tracker Teletalk Collector',
        'jobs': sorted(job_map.values(), key=lambda x: (x.get('posted_date') or '', x.get('id') or ''), reverse=True),
        'notices': sorted(notice_map.values(), key=lambda x: (x.get('published_date') or '', x.get('id') or ''), reverse=True),
    }
    import os
    os.makedirs('data', exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(payload['jobs'])} jobs and {len(payload['notices'])} notices to {OUT}")

if __name__ == '__main__':
    main()

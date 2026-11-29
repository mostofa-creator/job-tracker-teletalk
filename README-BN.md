# চাকরি ট্র্যাকার v0.4 — Teletalk Auto Sync

এই প্যাকেজে আছে:

- `Job-Tracker.html` — Android Chrome-এ খোলা যায় এমন অ্যাপ UI
- `scraper.py` — Alljobs by Teletalk-এর প্রকাশ্য তালিকা/নোটিশ থেকে তথ্য পড়ার Collector
- `.github/workflows/teletalk-sync.yml` — প্রতি ঘণ্টায় Collector চালানোর GitHub Actions workflow
- `data/jobs.json` — HTML অ্যাপের জন্য প্রকাশ্য JSON Feed
- `requirements.txt` — Python dependency

## গুরুত্বপূর্ণ সীমাবদ্ধতা

1. Teletalk-এর কোনো অফিসিয়াল Public API এই পর্যায়ে নিশ্চিত করা যায়নি। Collector প্রকাশ্য HTML পেজ পড়ার best-effort parser; পোর্টালের HTML পরিবর্তিত হলে parser আপডেট করতে হবে।
2. `robots.txt` পাওয়া গেলে Collector সেটি মেনে চলে। robots.txt পড়া না গেলে নিরাপদভাবে থেমে যায়; 404 হলে প্রকাশিত robots rule নেই ধরে কম গতিতে চলে। ওয়েবসাইটের Terms/ব্যবহারের শর্তও ব্যবহারকারীকে যাচাই করতে হবে।
3. GitHub Actions প্রতি ঘণ্টায় ডেটা আপডেট করার চেষ্টা করবে। GitHub schedule দেরি করতে পারে; এটি তাৎক্ষণিক নিশ্চয়তা নয়।
4. অ্যাপ খোলা থাকলেই ব্যাকগ্রাউন্ডে Push Notification আসবে—এমন নয়। HTML অ্যাপ খোলার সময় বা Sync বাটনে চাপলে JSON Feed পড়বে।
5. Private Jobs পোর্টালে না থাকলে Collector কৃত্রিমভাবে কোনো বিজ্ঞপ্তি তৈরি করবে না।

## GitHub-এ চালু করার নিয়ম

1. GitHub-এ `job-tracker` নামে একটি **Public** repository তৈরি করো। Default branch `main` রাখো।
2. এই ZIP Extract করো। ZIP-এর ভেতরের ফাইল ও ফোল্ডারগুলো repository-এর root-এ আপলোড করো। `.github/workflows/teletalk-sync.yml` ফোল্ডার-পাথ ঠিক একই রাখতে হবে।
3. GitHub repository-তে **Actions** ট্যাব খোলো। যদি workflow disabled থাকে, Enable করো।
4. `Teletalk Circular Auto Sync` workflow নির্বাচন করে **Run workflow** চাপো।
5. Run শেষ হলে `data/jobs.json` ফাইলে সংগৃহীত তথ্য তৈরি/আপডেট হবে। প্রথম রান ব্যর্থ হলে Actions-এর log দেখে error শনাক্ত করতে হবে।
6. HTML ফাইলটি ফোনে Chrome-এ খোলো। Settings → Teletalk Feed URL-এ এই URL বসাও:

   `https://raw.githubusercontent.com/mostofa-creator/job-tracker/main/data/jobs.json`

7. Feed URL সংরক্ষণ করে Circulars পেজে **এখন Sync করুন** চাপো।

যদি GitHub username বা repository name আলাদা হয়, URL-এ সেগুলো বদলাতে হবে।

## Collector নিজে পরীক্ষা

Python 3.11 বা নতুন সংস্করণে:

```bash
pip install -r requirements.txt
python scraper.py
```

Collector Teletalk-এর robots policy অমান্য করে না এবং প্রতি অনুরোধের মাঝে বিরতি রাখে। অস্বাভাবিক বেশি request, login, captcha, access restriction বা application submission কোনো কিছুই করে না।

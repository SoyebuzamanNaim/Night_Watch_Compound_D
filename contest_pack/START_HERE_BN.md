# Night Watch: শুরু করার নির্দেশনা

প্রস্তুত: ১০ ডিসেম্বর ২০২৬। এই প্যাকেট Mission 01 preliminary-এর জন্য।

## তোমার confirm করা সিদ্ধান্ত

- Python + FastAPI; Supabase PostgreSQL; Render Free Web Service।
- Gemini primary compiler; Gemini ব্যর্থ হলে Groq fallback, একই request deadline-এর মধ্যে।
- AI শুধু SESSION_START / RULES_UPDATE-এর ইংরেজি rules compile করবে। সব financial decision নির্দিষ্ট code চালিয়ে হবে।
- External uptime monitoring: UptimeRobot Free Keyword monitor, প্রতি ৫ মিনিটে /health-এ GET, keyword: ok। এটি availability guarantee নয়।
- Redis default off। একটি instance-এ memory cache + PostgreSQL compiled-rule cache আগে ব্যবহার হবে। বাস্তব benchmark-এ প্রয়োজন ও লাভ প্রমাণ হলে optional Redis; টাকা খরচের upgrade স্বয়ংক্রিয় নয়।
- Frontend এই round-এ judged নয়; API correctness, tests ও deployment-ই scope।

## প্রথমে কী করবে

১. ZIP extract করো। Coding agent-কে এই পুরো folder পড়ার access দাও।
২. RUN_ALL_PROMPTS.md-এর “Paste this into your coding agent” অংশের নির্দেশ দাও। Agent প্যাকেটের absolute path শনাক্ত করবে এবং event-এর মধ্যে তৈরি একটি নতুন application repository-তে কাজ করবে।
৩. Secret value chat বা README-তে বসাবে না। Gemini ও Groq keys, Supabase DATABASE_URL, প্রয়োজনে CA certificate স্থানীয় secret/environment ও Render secret settings-এ দাও।
৪. Repository আগে তৈরি থাকলে URL এবং creation time agent-কে দাও। Supabase আগে তৈরি থাকলে region জানাও। Agent নতুন resource বানানোর আগে বিদ্যমান অনুমোদিত resource শনাক্ত করবে।
৫. Agent prompts/00 থেকে prompts/11 পর্যন্ত ক্রমে কাজ করবে। prompts/12 শুধু interruption/recovery-এর জন্য। প্রতিটি ছোট ধাপে আবার confirmation চাইবে না; পরীক্ষা, evidence ও commit শেষে পরের ধাপ চলবে।

## জরুরি সময়

- Submission deadline: ১০ ডিসেম্বর ২০২৬, রাত ১০টা, Asia/Dhaka (16:00 UTC)।
- ২১:২০-এর মধ্যে মূল features শেষ করার লক্ষ্য; ২১:৪০-এর মধ্যে live verification ও final release প্রস্তুত; ২১:৫০-এর মধ্যে submission-এর লক্ষ্য। এগুলো engineering target, official deadline বদলায় না।
- কোনো target ইতিমধ্যে পেরিয়ে গেলে মিথ্যা completed দেখাবে না। অবশিষ্ট সময় দেখে critical fixes, tests, video ও submission prioritise করবে।
- Official problem statement evaluation শেষ ১২ ডিসেম্বর রাত ১০টা বলেছে; rulebook ও event site ১৪ ডিসেম্বর রাত ১০টা পর্যন্ত unchanged/live বলেছে। দীর্ঘতর সময় অনুসরণ করো।
- Deadline-এর পরে code commit/redeploy/config/schema পরিবর্তন করবে না। স্বাভাবিক event processing ও monitoring চলবে।

## এই ZIP কী এবং কী নয়

এতে রয়েছে implementation prompts, মূল নথি, বিস্তারিত semantics, machine-readable feature catalog, test vectors, একটি runnable HTTP fixture replay tool এবং deployment/failover/uptime instructions। এটি একটি সম্পূর্ণ application নয়।

প্যাকেটের যাচাইয়ের ফল evidence/PACK_VALIDATION.json-এ থাকবে। Application, actual Gemini/Groq calls, Render deployment, database migration ও uptime monitor বাস্তবে চালানো না হলে completed বলা যাবে না। সেই অবস্থাগুলো evidence/APPLICATION_STATUS.json-এ আলাদা আছে।

## সব দ্রুত দেখতে

- DECISIONS.md: approved stack, budget, optional Redis rule।
- AGENTS.md: coding agent-এর স্থায়ী কাজের নিয়ম।
- spec/ASSUMPTIONS.md: নথির যেসব জায়গা স্পষ্ট নয়, সেগুলোর provisional policy।
- spec/CONFORMANCE_MATRIX.md: কোন নিয়মের কোন implementation ও test দরকার।
- spec/FEATURE_REGISTRY.json: সব ৪৯ feature ও ৮ built-in-এর সংজ্ঞা।
- deployment/RENDER_SUPABASE_UPTIME.md: deploy, database, uptime, freeze।
- deployment/.env.example: environment variable নাম; এটি secret নয়।

## Sample replay চালানোর নিয়ম

Application চালু হওয়ার পরে, প্যাকেটের root থেকে:

    python -m pip install -r tools/requirements.txt
    python tools/replay_night.py --base-url http://127.0.0.1:8000 --fixture sources/Night_Watch_Night_0.json --report local-replay.json

Hosted API-র জন্য base URL বদলাবে। Runner নতুন session IDs ব্যবহার করে, original fixture বদলায় না, এবং out-of-order wave [4,3] concurrent ভাবে পাঠায়। Report pass মানে ওই fixture-এর tested graded fields pass; পুরো hidden grader pass-এর দাবি নয়। Explanation-এর presence স্বয়ংক্রিয়ভাবে পরীক্ষা হয়; অর্থ সঠিক কি না reviewer দেখে।

শেষে দরকার: public HTTPS base URL, repository access/link, deployed commit SHA, README with AI/open-source credits, explanation video এবং submission receipt।

# Chat accuracy

Run on 2026-12-20 with openai/gpt-oss-120b.

- **main**: 19 of 25 correct, 2 wrong, 4 without an answer
- **held-out**: 5 of 5 correct, 0 wrong, 0 without an answer
- Search missed the needed text for 2 questions.
- Not run because the AI could not be reached: 0.

| id | question | result | search | answer |
|---|---|---|---|---|
| q01 | How much living money do I need to show for a student visa? | wrong | missed | You must provide evidence of 12 months of living costs (or a pro‑rata amount) for the primary applicant and any family members, plus travel expenses – AUD 2,000 if applying from outside Australia or A |
| q02 | Can I work on a student visa? | correct | found | Yes – on a Student visa you may work up to 48 hours each fortnight while your course is in session, but students doing a master’s by research or a doctoral degree (and their families) have no work lim |
| q03 | How much does a student visa cost? | no answer | found | I couldn't write an answer I can stand behind. These parts of the official pages look closest. |
| q04 | Can I bring my partner on a student visa? | correct | found | Most student visa applicants cannot include a partner after 2 October 2026 unless they meet an exemption category. Exemptions are available if you are a PhD (Doctoral) student or if you are sponsored  |
| q05 | Do I need health insurance as a student? | correct | found | Yes – if you hold a Student visa you must have Overseas Student Health Cover for the whole time you stay in Australia, and every family member must be covered too, unless you are a Norwegian, Swedish  |
| q06 | Where do I have to apply for a student visa from? | correct | found | Most student visa applications must be lodged from outside Australia, especially from 2 October 2026 onward. You can only apply while in Australia if you hold an eligible visa and meet one of the exem |
| q07 | How long can I stay on a student visa? | correct | found | You can stay on a Student visa for up to 6 years, with the exact period set by the type and length of your course. If you are a primary‑school child starting years 1‑4, the visa is usually limited to  |
| q08 | How much money must I show for my child on a student visa? | wrong | missed | You need to show at least AUD13,502 per year for each school‑age child’s schooling costs. In addition, you should include travel expenses for the child – AUD2,500 if you’re applying from East or South |
| q09 | What travel cost must I show if I apply for a student visa in Australia? | correct | found | You need to show at least AUD 1,000 for travel costs when you lodge the Student visa from within Australia. If you will be returning to Africa, you must include AUD 1,500 instead. |
| q10 | Do UK passport holders need an English test for a student visa? | no answer | found | I couldn't write an answer I can stand behind. These parts of the official pages look closest. |
| q11 | What parental income can I use instead of savings for a student visa? | correct | found | You can replace savings by showing that your parent(s) earned at least AUD 87,856 in the 12 months before you apply, or if you are bringing family members the required income is AUD 102,500 for that p |
| q12 | What is the age limit for the graduate visa? | no answer | found | I couldn't write an answer I can stand behind. These parts of the official pages look closest. |
| q13 | How much does the 485 visa cost? | no answer | found | I couldn't write an answer I can stand behind. These parts of the official pages look closest. |
| q14 | How long can I stay on the post-vocational stream of the 485? | correct | found | You can stay in Australia for 18 months on the post‑vocational stream of the Temporary Graduate (subclass 485) visa. Hong Kong and British National Overseas passport holders may stay up to 5 years. |
| q15 | Do I have to be in Australia to apply for the 485? | correct | found | Yes – you must be in Australia (but not in immigration clearance) when you apply for a Subclass 485 visa, though you can be in or outside Australia when a decision is made. |
| q16 | I have a research masters. How old can I be for the 485? | correct | found | You must be 35 years old or younger when you apply, but if you are using a research master’s (or doctoral) degree you can be under 50 years old. |
| q17 | How many points do I need for the 189 visa? | correct | found | You must have at least 65 points to be eligible for a Skilled Independent (subclass 189) visa, although an invitation may require a higher score depending on your expression of interest. |
| q18 | How many points is superior English worth? | correct | found | Superior English is worth 20 points. |
| q19 | What is the age limit for the 189? | correct | found | You must be under 45 years old when you are invited to apply for a Skilled Independent (subclass 189) visa; you can still apply if you turn 45 after the invitation, but not if you turn 45 before it. |
| q20 | Is the 189 a permanent visa? | correct | found | Yes, the Skilled Independent visa (subclass 189) is a permanent visa that lets you stay in Australia indefinitely, although its travel component expires after five years. |
| q21 | How many points do I get for being 28 years old? | correct | found | You receive 30 points for being 28 years old. |
| q22 | What level of English do I need for the 189? | correct | found | You must have at least competent English at the time of invitation for a Skilled Independent (subclass 189) visa. Competent English carries 0 points, while higher levels (proficient = 10 points, super |
| q23 | what about my children? | correct | found | Most Student visa applicants cannot include family members unless they qualify for an exemption category. You may include a child only if they are unmarried and under 18 years old when the visa is fin |
| q24 | Can I get a tourist visa for my parents? | correct | - | I couldn't find an answer to that in the official pages I have. |
| q25 | Which university should I choose? | correct | - | I couldn't find an answer to that in the official pages I have. |
| q26 | How much money do I need to show for my partner on a student visa? | correct | found | You must show at least AUD 10,394 for your partner’s 12‑month living costs. If you rely on your partner’s income, they need a personal annual income of AUD 87,856 in the 12 months before you apply (or |
| q27 | How long does the 189 travel component last? | correct | found | The travel component of a Subclass 189 visa is valid for 5 years from the date the visa is granted. |
| q28 | How long can a Hong Kong passport holder stay on the post-vocational 485? | correct | found | A Hong Kong passport holder can stay on the post‑vocational Temporary Graduate (subclass 485) visa for up to 5 years. |
| q29 | How many points is a doctorate worth? | correct | found | A doctorate (PhD) from an Australian or recognised overseas institution is worth 20 points. If the doctorate (or a research master’s) includes at least two academic years of study in a specified STEM  |
| q30 | How much does the 189 visa cost? | correct | - | I couldn't find an answer to that in the official pages I have. |

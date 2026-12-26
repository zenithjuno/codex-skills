# codex-skills

ชุด **Agent Skills** ที่ผมใช้จริงในงานสอนคณิตศาสตร์และการทำสื่อการเรียนรู้ — ใช้ได้ทั้ง **Codex** และ **Claude Code**
เขียนโดยครูคณิตศาสตร์ที่ไม่ใช่ developer จึงเน้น *ตรวจสอบได้ · พึ่งพา dependency น้อย · อธิบายเป็นภาษาคน*

> A set of agent skills for Thai mathematics teaching materials and educational-game development.
> Authored by a maths teacher (non-developer); the design bias is toward verifiable output, minimal
> dependencies, and plain-language explanation. Skill bodies are in English (model-facing);
> some domain terms are Thai because the output is Thai teaching material.

---

## กระบวนการทำงาน (workflow)

| skill | ทำอะไร |
|---|---|
| [`task-scoping`](task-scoping) | ตัดสินก่อนลงมือว่างานนี้เป็น S / M / L แล้วเลือกกระบวนการที่เบาที่สุดที่ยังปลอดภัย |
| [`grill-to-build`](grill-to-build) | ออกแบบก่อนสร้าง — ซักผู้ใช้ด้วยคำถามที่มีข้อเสนอแนะกำกับ ล็อกทุกการตัดสินใจลง ledger แล้วออก BLUEPRINT + CONSTRUCTION_PLAN · ไม่เริ่ม build จนกว่าจะอนุมัติ |
| [`plan-scrutinize`](plan-scrutinize) | อ่านแผนแบบคนนอก **ก่อน** ลงมือ เพื่อจับความผิดพลาดราคาแพงตอนที่ยังแก้ด้วยประโยคเดียวได้ |
| [`build-changelog`](build-changelog) | คุม build ยาว ๆ โดยไม่ต้องแบกประวัติไว้ใน context — hot state หนึ่งไฟล์ + audit log แบบ append-only ค้นด้วย id |
| [`handoff`](handoff) | สรุปสถานะเพื่อไปคุยต่อใน session ใหม่โดยไม่เสียบริบท |
| [`whats-next`](whats-next) | บอกว่าตอนนี้อยู่ตรงไหนของวงจร แล้วควรทำอะไรต่อ **หนึ่งอย่าง** |

## คุณภาพและการตรวจสอบ (quality)

| skill | ทำอะไร |
|---|---|
| [`systematic-debugging`](systematic-debugging) | ห้ามแก้ก่อนหาสาเหตุ — 4 เฟส และถ้าแก้ไม่หาย 3 ครั้งให้หยุดตั้งคำถามกับสถาปัตยกรรม |
| [`verification-before-completion`](verification-before-completion) | ห้ามบอกว่า "เสร็จ/ผ่าน/แก้แล้ว" ถ้ายังไม่ได้รันคำสั่งพิสูจน์ในเทิร์นนั้น |
| [`karpathy-guidelines`](karpathy-guidelines) | กันนิสัยเสียของ LLM — อย่าซับซ้อนเกิน แก้เท่าที่จำเป็น บอกสมมติฐาน ตั้งเกณฑ์สำเร็จที่วัดได้ |
| [`feedback-to-leverage`](feedback-to-leverage) | เวลาโดนแก้งานซ้ำ ๆ ให้เปลี่ยนเป็นการ์ดถาวรที่เล็กที่สุด (เทสต์ / กฎ / เอกสาร) แทนการจำเอาเอง |
| [`retro`](retro) | สั่งเองด้วย `/retro` หลังจบ session ที่ติดขัด — ไล่ดูว่า agent สะดุดตรงไหน แล้วเสนอการแก้สภาพแวดล้อมที่เล็กที่สุด (เช็ก / ตัวชี้ทาง / helper / ลบคำสั่งที่ไม่มีผล) · เสนอเท่านั้น ไม่แก้เอง |
| [`distill`](distill) | สั่งเองด้วย `/distill` หลังจบงานที่มีบทเรียนหรือจุดเปลี่ยน — สรุปว่าอะไรทำให้ผลดี/ไม่ดีเพื่อให้คนได้เรียนรู้ด้วย แล้วเสนอจดลง rule / skill / memory (หรือเก็บเป็น takeaway เปล่าๆ) · เสนอเท่านั้น ไม่แก้เอง |
| [`blind-answer-key-audit`](blind-answer-key-audit) | ตรวจเฉลยด้วยการ **แก้โจทย์ใหม่แบบไม่ดูเฉลย** แล้วค่อยเทียบ |
| [`skill-creator`](skill-creator) | สร้าง/ปรับ skill ใหม่ พร้อมรัน eval วัดผล benchmark และจูน description ให้ trigger แม่นขึ้น (ของ Anthropic) |

## สื่อการสอนภาษาไทย (Thai teaching material)

| skill | ทำอะไร |
|---|---|
| [`thai-math-docx`](thai-math-docx) | สร้าง/แก้/ตรวจไฟล์ Word คณิตศาสตร์ภาษาไทย รวมสมการ OMML และการตรวจความปลอดภัยตอนแทรกเนื้อหา |
| [`thai-font-normalize`](thai-font-normalize) | บังคับฟอนต์ไทยใน .docx ให้เป็น TH Sarabun New กันตกไป Angsana New ตอน export PDF หรือ clear formatting |
| [`math-handout-sandbox`](math-handout-sandbox) | ออกแบบสื่อคณิตศาสตร์แบบครูนำ คุยก่อนแล้วค่อยผลิต |
| [`docx-question-renumber`](docx-question-renumber) | รันเลขข้อใหม่ในไฟล์ Word ที่พิมพ์เลขเอง (1. 2. 3. / 1) 2) 3)) ตั้งฟอนต์เลขให้เหมือนกันทุกข้อ แล้วเช็กการตัดหน้าด้วย Word |
| [`docx-manual-toc`](docx-manual-toc) | อัปเดต/เพิ่มหัวข้อในสารบัญพิมพ์มือ (tab ไม่ใช้ Heading) โดยเอาเลขหน้าจาก PDF ที่ Word export เอง |
| [`soffice-runtime-fix`](soffice-runtime-fix) | ซ่อม LibreOffice/soffice ที่พังหลัง Codex อัปเดต runtime บน macOS |

## เกมการเรียนรู้ (HTML/JS learning games)

| skill | ทำอะไร |
|---|---|
| [`learning-game-design`](learning-game-design) | ออกแบบเกมการเรียนรู้แบบเบา — จากเป้าหมายการเรียนรู้ → loop → แผนเนื้อหา |
| [`game-content-audit`](game-content-audit) | ตรวจ **ความถูกต้องของเนื้อหา** ที่เกมสร้าง + ความสมบูรณ์/ความเป็นส่วนตัวของข้อมูลผู้เล่น (สคริปต์ Python stdlib ล้วน) |
| [`learner-playtest`](learner-playtest) | เก็บและวิเคราะห์ feedback จาก **ผู้เรียนจริง** (AI ไม่จำลองผู้เล่นแทน) |
| [`ship-check`](ship-check) | ด่านสุดท้ายก่อนปล่อยให้ผู้เรียนใช้ — สแกนหา ship-blocker + dry-run + เช็กลิสต์ความพร้อม |
| [`playwright`](playwright) | ขับเบราว์เซอร์จริงจาก terminal เพื่อทดสอบหน้าเว็บ |
| [`frontend-design`](frontend-design) | แนวทางออกแบบหน้าเว็บ/UI ให้มีทิศทางชัดและไม่ดูเป็นเทมเพลตซ้ำ ๆ (ของ Anthropic) |
| [`ui-ux-pro-max`](ui-ux-pro-max) | คลังฐานข้อมูล Design System ในเครื่อง (คู่สีตามโดเมน ฟอนต์ สไตล์ กราฟ 23 stack) ใช้เสริมร่วมกับ `frontend-design` |
| [`web-design-guidelines`](web-design-guidelines) | ตรวจโค้ด UI/Accessibility หลังสร้างเสร็จตามกฎ Vercel 100+ ข้อ (ชี้เป็น `file:line`) |
| [`answer-me-with-html`](answer-me-with-html) | ตอบคำถามซับซ้อนเป็นหน้า HTML หน้าเดียว (ผัง ตาราง แถบงบ) — มีโน้ตภาษาไทย งบประมาณ และสมการ |

---

## 🖥️ อ่านตรงนี้ก่อน ถ้าคุณคือ AI agent ที่ทำงานอยู่บนเครื่องต้นทาง

**`~/.agents/skills/` คือทั้งโฟลเดอร์ทำงานจริงและตัว repo นี้ — ไม่ใช่สำเนา**

- **แหล่งความจริงเดียวคือดิสก์** ที่ `~/.agents/skills/<name>/` — แก้ที่นี่ที่เดียว
- `~/.claude/skills/<name>` และ `~/.gemini/config/skills/<name>` เป็น **symlink ชี้กลับมาที่นี่ทุกตัว** ไม่ใช่ไฟล์คนละชุด → แก้ที่เดียวเห็นทุก agent ไม่มีวัน drift
- **GitHub มีไว้เพื่อ ประวัติ / สำรอง / ทบทวน diff เท่านั้น ไม่ใช่ที่ติดตั้ง**
- 🚫 **ห้าม `git clone` ทับ `~/.agents/skills`** — มันเป็น repo อยู่แล้ว โคลนทับจะพังของจริง
  ถ้าจะดูของเก่าใช้ `git show <commit>:<path>` แทน

> ### ⚠️ `git ls-files` ไม่ใช่รายชื่อสกิลทั้งหมด
>
> บนดิสก์มีสกิลที่ **มีอยู่จริงและใช้งานได้ แต่จงใจไม่ track** (ดู [`.gitignore`](.gitignore)):
> **`pdf/`**, **`impeccable/`**, และ **`autoglm-browser-agent/`**
>
> ถ้าจะตรวจว่า "เครื่องนี้มีสกิลอะไรบ้าง" ให้ `ls ~/.agents/skills/` **อย่าดูจากรายการไฟล์ใน git**
> เพราะจะสรุปผิดว่าสกิล `pdf` ไม่มีอยู่

เพิ่มสกิลใหม่แล้วต้องอัปเดต symlink ให้ Claude และ Antigravity เห็นด้วย (ทำซ้ำได้ ไม่พังของเดิม):

```bash
python3 ~/.agents/skills/tools/skill_release.py symlinks
```

ปล่อยการเปลี่ยนแปลงด้วย [protocol กลาง](skill-release/SKILL.md) เท่านั้น:

```bash
cd ~/.agents/skills
python3 tools/skill_release.py preflight --skill <skill-name>
# แก้และทดสอบเฉพาะ skill นั้น
python3 tools/skill_release.py release --skill <skill-name> --message "..."
```

คำสั่งนี้จะยืนยันว่า local และ GitHub เป็น mirror เดียวกันก่อนและหลัง release
จึงห้ามใช้ `git add -A && git commit && git push` แบบกว้าง ๆ เป็นทางลัด

---

## 📦 ติดตั้งบนเครื่องอื่น

*(ส่วนนี้สำหรับเครื่องที่ยังไม่มีสกิลชุดนี้ — ไม่ใช่เครื่องต้นทางด้านบน)*

```bash
git clone https://github.com/zenithjuno/codex-skills.git ~/.agents/skills
python3 ~/.agents/skills/tools/skill_release.py symlinks
```

> **ทั้งสองเครื่องมือ cache รายชื่อสกิล — ต้องรีสตาร์ตถึงจะเห็นของใหม่**

แต่ละสกิลมี `SKILL.md` (frontmatter `name` + `description` สำหรับ Claude) และส่วนใหญ่มี
`agents/openai.yaml` (สำหรับ Codex) — แต่ละเครื่องมืออ่านส่วนของตัวเองและไม่สนใจอีกส่วน
จึงใช้ต้นฉบับเดียวร่วมกันได้

---

## ลิขสิทธิ์และที่มา

โค้ดและเอกสารที่เขียนเองอยู่ภายใต้ [MIT](LICENSE) — ยกเว้นส่วนที่ระบุไว้ด้านล่าง

| skill | ที่มา | สัญญาอนุญาต |
|---|---|---|
| `playwright` | จาก [openai/skills](https://github.com/openai/skills/tree/main/skills/.curated/playwright) (curated) — เดิม README ระบุผิดว่า microsoft/playwright-cli | Apache-2.0 — ดู [`playwright/LICENSE.txt`](playwright/LICENSE.txt) และ [`NOTICE.txt`](playwright/NOTICE.txt) |
| `systematic-debugging` | ดัดแปลงจาก [obra/superpowers](https://github.com/obra/superpowers) | MIT (เล็มและปรับให้เข้ากับงาน Apps Script/HTML) |
| `verification-before-completion` | ดัดแปลงจาก [obra/superpowers](https://github.com/obra/superpowers) | MIT |
| `karpathy-guidelines` | จาก [forrestchang/andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills) เรียบเรียงจากข้อสังเกตของ [Andrej Karpathy](https://x.com/karpathy/status/2015883857489522876) | MIT |
| `answer-me-with-html` | จาก [QingYunA/answer-me-with-html](https://github.com/QingYunA/answer-me-with-html) + โน้ตภาษาไทย/งบประมาณ/สมการของเรา | MIT |
| `frontend-design` | จาก [anthropics/skills](https://github.com/anthropics/skills/tree/main/skills/frontend-design) © Anthropic, PBC + ปรับ `description` กันชน | Apache-2.0 — ดู [`frontend-design/LICENSE.txt`](frontend-design/LICENSE.txt) |
| `ui-ux-pro-max` | จาก [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) + ปรับขอบเขต/path ข้ามค่าย | MIT — ดู [`ui-ux-pro-max/LICENSE.txt`](ui-ux-pro-max/LICENSE.txt) |
| `web-design-guidelines` | จาก [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills/tree/main/skills/web-design-guidelines) + ปรับ `description` โหมด audit | ตามต้นทาง Vercel Labs |
| `skill-creator` | จาก [anthropics/skills](https://github.com/anthropics/skills/tree/main/skills/skill-creator) © Anthropic, PBC — ไม่ได้แก้ไข | Apache-2.0 — ดู [`skill-creator/LICENSE.txt`](skill-creator/LICENSE.txt) |

### สกิลที่ยืมมา: รับอัปเดตจากต้นทาง

สกิลในตารางด้านบนมีไฟล์ `UPSTREAM.md` บอกว่ามาจาก repo ไหน และ **commit ไหนเป็นฐาน** ของสำเนาเรา
(ไม่ต้องเก็บต้นฉบับซ้ำ — git ดึงไฟล์ ณ commit นั้นได้เสมอ) ส่วนที่เราแก้เองจะถูกรักษาไว้ตอนรวม:

```bash
python3 tools/upstream_sync.py check                 # ต้นทางเปลี่ยนอะไรตั้งแต่ฐาน
python3 tools/upstream_sync.py merge <skill> --dry-run
python3 tools/upstream_sync.py merge <skill>         # รวมแบบ 3 ทาง ชนกันจะหยุดและไม่ขยับฐาน
python3 tools/upstream_sync.py pin <skill> <commit>  # หลังแก้จุดชนเอง
```

แล้วปล่อยด้วย `skill_release.py` ตามปกติ · ห้ามอัปเดตด้วยการคัดลอกทับทั้งโฟลเดอร์ (ของที่เราแก้จะหาย)

**ไม่รวมอยู่ใน repo นี้โดยตั้งใจ** (ดู [`.gitignore`](.gitignore)) — เป็นของบุคคลที่สาม ไม่ใช่ผลงานเรา
และไม่มีสิทธิ์เผยแพร่ต่อ:

- `pdf/` — © Anthropic PBC, all rights reserved (ต่างจาก `frontend-design` และ `skill-creator` ที่ Anthropic เปิดเป็น Apache-2.0)
- `.system/` — สกิลระบบที่มากับ Codex (`skill-creator` ฉบับของ Codex — คนละตัวกับ `skill-creator/` ของ Anthropic ด้านบน, `skill-installer`, `openai-docs`, `imagegen`, `plugin-creator`, `review-agent`)

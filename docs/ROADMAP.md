# Roadmap

Gap analysis of the learning experience and the planned work. Scoring rules (XP, points, leaderboard) are fixed by the product owner and are not changed by any item below.

## Shipped in 2.7.0
| Gap | Solution |
|---|---|
| Students could not tell whether they were ready for the exam | Readiness score with tips |
| No way to keep hard questions or add notes | Saved questions + notes + practice mode |
| Little daily motivation beyond the streak | Daily quests (no XP) |
| No long-term view of consistency | 12-week activity calendar |

## Next
1. **Offline / PWA** – service worker caching static assets (versioned by `APP_VERSION`), never caching API responses; `/sw.js` served from the root with `no-cache`; offline fallback page.
2. **Spaced repetition** – schedule mastered mistakes for review after 1/3/7/14 days instead of dropping them.
3. **Road-sign flashcards / quiz** – flip-card and quiz modes on top of the existing signs library.
4. **Exam date countdown and study plan** – student sets the exam date; the daily target adapts.
5. **Certificates** – printable course-completion certificate for the founder to issue.
6. **Parent view** – read-only progress link for a parent/guardian.
7. **Question reports** – students flag an unclear or wrong question; teachers triage.

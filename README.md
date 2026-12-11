<h1 align="center">🏐 Sideout</h1>

<p align="center"><b>Every NCAA Division I women's volleyball match from 2025 and 2026, replayed point by point.</b></p>

<p align="center">
Rankings · Scores · Bracket · Stats · Compare · Rally-by-rally court replays
</p>

<p align="center">
  <img src="docs/screenshots/game-center.png" alt="Sideout game center for a match" width="900">
</p>

---

## What it is

Sideout is a stats site and match replay viewer for college volleyball, styled like a sports network. It covers **every D1 team and every final match** from the 2025 and 2026 seasons: more than 10,000 matches across roughly 350 D1 programs and thousands of players. You can browse the rankings, follow your teams, and open any match to watch it unfold rally by rally on a drawn court.

The data comes from NCAA.com box scores and play-by-play. During the season it refreshes every hour, so new results show up shortly after a match goes final.

---

## Features

### 🏆 Rankings and team stats
The final AVCA top 25, with records, hitting percentage, opponent hitting percentage and share of rallies won. Next to it, an **offense vs defense chart** places every D1 team by how well it hits and how well it holds opponents down. Below that is a sortable, filterable table of all D1 teams.

<img src="docs/screenshots/rankings.png" alt="Rankings page with the top 25 and the offense vs defense chart" width="900">

### 📅 Scores, day by day
Pick any day of the season from the date strip and see every final as a scoreboard card. Each card shows set‑by‑set scores, records, rankings and team hitting. You can filter to **top 25 games**, **top 25 vs top 25**, **your teams** or **one conference**. If you'd rather sort, switch to the full‑season list.

<img src="docs/screenshots/scores.png" alt="Scores page with the date strip and game cards" width="900">

### 🎯 Game center for every match
Every match gets its own game center:

- **Scoreboard header** in both teams' colours, with the final, the date and the tournament round
- **Line score** for each set, plus hitting %, kills, blocks and aces
- **Game leaders** in kills, assists, digs, blocks and aces for each team
- **Head to head**: every other meeting between the two teams across both seasons
- **Box scores** for both teams, and **hitting % by set**

### 📝 Automatic match recap
Every match comes with a written recap of what happened, plus each team's **strengths, weaknesses and top performers**. It covers hitting efficiency, serving pressure, serve receive, side‑out rate, scoring runs and comebacks.

<img src="docs/screenshots/recap.png" alt="Match recap with strengths and weaknesses" width="900">

### 🏐 Gamecast: replay any match on the court
Step through a match **one rally at a time**, or press Play and watch it run:

- **All twelve players on the court**, placed by role (setter, outsides, middles, opposite, libero), with jersey numbers and names
- **Kill, block, ace and error tags** on the players involved
- **Arrows** showing who made the play and which side of the net it went to
- **Rotation numbers** for both teams, and who is serving
- **Substitutions** shown as they happen
- A **play‑by‑play feed** next to the court. Click any point to jump straight to it.
- **Share rally** copies a link that opens on that exact set and rally

<img src="docs/screenshots/gamecast.png" alt="Gamecast with the court and play-by-play feed" width="900">

### 📈 Win probability and momentum
A **win probability chart** for the whole match, updated after every rally. It's based on each team's season serving and side‑out rates, the score, who is serving and sets won. Click anywhere on the chart to jump to that moment. The **momentum chart** shows each set's score margin rally by rally, with every kill, block, ace and error marked.

<img src="docs/screenshots/win-probability.png" alt="Win probability chart across five sets" width="900">

<img src="docs/screenshots/momentum.png" alt="Momentum chart for one set" width="900">

There's more on every match page: a **running stat line** through the current rally, an **attack swing chart** of each top attacker's kills minus errors, and a list of **scoring runs** and **substitutions** for each set.

### 🗂️ NCAA tournament bracket
The full NCAA tournament drawn as a bracket for both seasons, from the first round to the national champion. Every matchup links to its game center, and the current tournament fills in as matches finish.

<img src="docs/screenshots/bracket.png" alt="NCAA tournament bracket" width="900">

### ⚖️ Compare teams or players
Put any two teams, or any two players, side by side. Mirrored stat bars show who's better in each category, including hitting %, kills, assists, aces, blocks, digs, serve errors, reception errors, side‑out % and more. When you compare teams, it also lists their meetings that season.

<img src="docs/screenshots/compare.png" alt="Comparing Nebraska and Texas" width="900">

### 🏫 Team pages
A banner in the team's colours with its logo, record and final ranking. Below it are season stat tiles, a **hitting % chart for every match** (wins and losses, with opponent hitting), a **rotation‑by‑rotation breakdown** of serving and side‑out success, the full roster with season stats, and every result. Tap **Follow** to add the team to your favourites, or **Compare** to line it up against anyone.

<img src="docs/screenshots/team.png" alt="Team page for Nebraska" width="900">

### 📊 Player stats and leaderboards
Sortable leaderboards for every D1 player. You can filter by position, conference, top 25 teams and minimum sets played, and rank by kills, hitting %, assists, aces, blocks, digs, points and per‑set rates. Each player has a page with a **match‑by‑match chart** and a full game log.

<img src="docs/screenshots/stats.png" alt="Player stat leaders" width="900">

### ⭐ Favourites
Follow your teams. Their latest results move to the front of the scores ticker, and the **My teams** filter on Scores shows only their games.

### 📱 Built for your phone
The whole site works on a phone. On small screens the court turns upright, with the net across the middle and one team above the other, so the players are big and easy to read.

<table>
  <tr>
    <td><img src="docs/screenshots/mobile-court.png" alt="Upright court on a phone" width="360"></td>
    <td><img src="docs/screenshots/mobile-scores.png" alt="Scores on a phone" width="360"></td>
  </tr>
</table>

### 🔎 And more
- **Scores ticker** of the latest top 25 results on every page
- **Search** for any team or player from the header
- **2025 / 2026 season switch** that keeps you on the same page
- **Team logos** throughout, and **light and dark mode**, which follows your device

---

## Good to know

- Court positions are drawn from each player's role, because the NCAA doesn't record exact spots on the floor. The scorer, setter, blockers, the player aced, rotations and subs all come from the official play‑by‑play.
- Arrows show who made the play and which side it went to, not the exact spot where the ball landed.
- About 6% of sets have incomplete play‑by‑play from the NCAA. Those replays skip some rallies and say so on the page. Set scores and box scores are always the official ones.
- Win probability is Sideout's own estimate, not an official stat.

---

<p align="center"><sub>Data: NCAA.com box scores and play-by-play. Team logos belong to their schools. Sideout is an independent fan project and is not affiliated with the NCAA.</sub></p>

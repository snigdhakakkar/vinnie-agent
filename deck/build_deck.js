// Builds vinnie-demo.pptx. Run from this folder:  node build_deck.js
// The proof slide reads its numbers from the newest file in ../eval/results/.

const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const SKILL_DIR = process.env.PPTX_SKILL_DIR;
const OUT = path.join(__dirname, "vinnie-demo.pptx");

// ── Theme: a wine list. Burgundy dominates, gold is the one sharp accent. ────
const THEME = {
  name: "Vinnie",
  headFontFace: "Bookman Old Style",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "2A1A1F", lt1: "FFFFFF", dk2: "6B1F33", lt2: "F3EEF0",
    accent1: "6B1F33", accent2: "C89B3C", accent3: "55683A",
    accent4: "A8323A", accent5: "8A7A7E", accent6: "2F5D62",
    hlink: "6B1F33", folHlink: "8A7A7E",
  },
};
const HEX = THEME.colors;
const MONO = "Courier New"; // the notebook's handwriting

// ── Eval numbers for the proof slide ─────────────────────────────────────────
function latestEval() {
  const dir = path.join(__dirname, "..", "eval", "results");
  const files = fs.readdirSync(dir).filter((f) => f.startsWith("run_") && f.endsWith(".json")).sort();
  if (!files.length) throw new Error("No eval results found. Run eval/run_eval.py first.");
  const data = JSON.parse(fs.readFileSync(path.join(dir, files[files.length - 1]), "utf8"));
  const cases = new Set(data.records.map((r) => r.case)).size;
  return { ...data.summary, cases, trials: data.trials };
}

async function icon(Component, hex, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(
    React.createElement(Component, { color: "#" + hex, size: String(size) })
  );
  const png = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + png.toString("base64");
}

(async () => {
  const ev = latestEval();
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
  pres.title = "Vinnie: the colleague who remembers dinner";
  pres.author = "Agents of Chaos";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;

  // ── Layouts ────────────────────────────────────────────────────────────────
  pres.defineSlideMaster({
    title: "Cover",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.55, w: 6.2, h: 1.3,
          fontSize: 66, bold: true, color: C.background1, align: "left", valign: "middle", margin: 0 },
          text: "Title" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.9, w: 6.2, h: 0.9,
          fontSize: 22, italic: true, color: C.accent2, align: "left", valign: "top", margin: 0 },
          text: "Subtitle" } },
    ],
  });
  pres.defineSlideMaster({
    title: "Course",
    background: { color: C.background1 },
    margin: [0.5, 0.5, 0.6, 0.5],
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: 0.5, y: 0.32, w: 9, h: 0.3,
          fontSize: 12, bold: true, color: C.accent2, charSpacing: 3, align: "left", valign: "middle", margin: 0 },
          text: "COURSE" } },
      { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.62, w: 9, h: 0.75,
          fontSize: 28, bold: true, color: C.text2, align: "left", valign: "middle", margin: 0 },
          text: "Title" } },
      { text: { text: "Vinnie  ·  Agents of Chaos",
          options: { x: 0.5, y: 5.2, w: 5, h: 0.25, fontSize: 10, color: C.accent5, margin: 0 } } },
    ],
    slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.25, fontSize: 10, color: C.accent5, align: "right" },
  });
  pres.defineSlideMaster({
    title: "Toast",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 1.5, w: 8.2, h: 1.7,
          fontSize: 36, bold: true, italic: true, color: C.background1, align: "center", valign: "middle", margin: 0 },
          text: "Closing line" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.9, y: 3.4, w: 8.2, h: 0.9,
          fontSize: 16, color: C.accent2, align: "center", valign: "top", margin: 0 },
          text: "Sign-off" } },
    ],
  });

  // ── Small builders ─────────────────────────────────────────────────────────
  const shadow = () => ({ type: "outer", color: "000000", opacity: 0.12, blur: 6, offset: 2, angle: 90 });
  const card = (slide, x, y, w, h, fill, name) =>
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y, w, h, rectRadius: 0.08, fill: { color: fill || C.background2 },
      line: { color: fill || C.background2, width: 0 }, shadow: shadow(), objectName: name,
    });
  const text = (slide, value, opts) => slide.addText(value, { isTextBox: true, margin: 0, valign: "top", ...opts });
  const badge = async (slide, Comp, x, y, d, fill, name) => {
    slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 },
      objectName: name + " badge" });
    slide.addImage({ data: await icon(Comp, "FFFFFF"), x: x + d * 0.25, y: y + d * 0.25, w: d * 0.5, h: d * 0.5,
      altText: name });
  };
  const course = (section, kicker, title) => {
    const slide = pres.addSlide({ masterName: "Course", sectionTitle: section });
    slide.addText(kicker, { placeholder: "kicker" });
    slide.addText(title, { placeholder: "title" });
    return slide;
  };

  // ── 1. Cover ───────────────────────────────────────────────────────────────
  pres.addSection({ title: "Welcome" });
  {
    const s = pres.addSlide({ masterName: "Cover", sectionTitle: "Welcome" });
    s.addText("Vinnie", { placeholder: "title" });
    s.addText("The colleague who remembers dinner", { placeholder: "body" });
    text(s, "Agents of Chaos  ·  Partner Basecamp  ·  Institutional Memory track",
      { x: 0.6, y: 4.75, w: 7, h: 0.3, fontSize: 12, color: C.background1 });
    s.addShape(pres.shapes.OVAL, { x: 6.9, y: 1.1, w: 2.6, h: 2.6, fill: { color: C.accent2 },
      line: { color: C.accent2, width: 0 }, objectName: "Wine glass badge" });
    s.addImage({ data: await icon(fa.FaWineGlassAlt, HEX.dk2, 512), x: 7.55, y: 1.75, w: 1.3, h: 1.3,
      altText: "Wine glass" });
    s.addNotes("Hello, we are Agents of Chaos. This is Vinnie. He plans our team dinners, and unlike the rest of us, he remembers what happened at the last one.");
  }

  // ── 2. The problem ─────────────────────────────────────────────────────────
  pres.addSection({ title: "The problem" });
  {
    const s = course("The problem", "APERITIVO  ·  THE PROBLEM", "Everyone has booked the wrong dinner");
    const items = [
      [fa.FaLeaf, "The steakhouse", "Booked for a client who has been vegetarian since March."],
      [fa.FaCalendarTimes, "The lost table", "Back at the venue that lost our reservation last time."],
      [fa.FaExclamationTriangle, "The seafood tower", "Ordered for a table that includes a shellfish allergy."],
    ];
    for (let i = 0; i < items.length; i++) {
      const x = 0.5 + i * 3.1;
      card(s, x, 1.65, 2.8, 2.35, null, "Problem card " + (i + 1));
      await badge(s, items[i][0], x + 0.25, 1.9, 0.7, C.accent1, items[i][1]);
      text(s, items[i][1], { x: x + 0.25, y: 2.75, w: 2.3, h: 0.35, fontSize: 16, bold: true, color: C.text1 });
      text(s, items[i][2], { x: x + 0.25, y: 3.12, w: 2.3, h: 0.75, fontSize: 14, color: C.text1 });
    }
    text(s, "Somebody knew. It was in an old email, a chat thread, or the head of the person who left.",
      { x: 0.5, y: 4.3, w: 9, h: 0.6, fontSize: 16, italic: true, color: C.text2 });
    s.addNotes("Ask the room who has done one of these. The knowledge existed every time. It just was not where the person booking could find it. That is the institutional memory problem, at the size of a dinner.");
  }

  // ── 3. Meet Vinnie and the menu ────────────────────────────────────────────
  {
    const s = course("The problem", "YOUR HOST", "Meet Vinnie, and tonight's menu");
    card(s, 0.5, 1.65, 4.3, 3.2, null, "Order ticket");
    text(s, "THE ORDER", { x: 0.75, y: 1.85, w: 3.8, h: 0.25, fontSize: 11, bold: true, color: C.accent2, charSpacing: 3 });
    text(s, "We ask one question, three times, in three separate sessions:",
      { x: 0.75, y: 2.15, w: 3.8, h: 0.55, fontSize: 14, color: C.text1 });
    text(s, "“Plan next Friday's Acme client dinner. Priya, Dave, Sam and Marco are coming. Pick the venue, the food and the wine, under $90 a bottle.”",
      { x: 0.75, y: 2.8, w: 3.8, h: 1.85, fontSize: 15, italic: true, color: C.text2, fontFace: MONO });

    card(s, 5.2, 1.65, 4.3, 3.2, C.text2, "Menu card");
    text(s, "TONIGHT'S MENU", { x: 5.45, y: 1.85, w: 3.8, h: 0.25, fontSize: 11, bold: true, color: C.accent2, charSpacing: 3 });
    const menu = [
      ["Antipasto", "Session 1: he learns the team"],
      ["Primo", "Session 2: the facts change"],
      ["Secondo", "Session 3: a rumour arrives"],
      ["Dolce", "The proof: 15 test cases"],
    ];
    menu.forEach(([name, line], i) => {
      const y = 2.25 + i * 0.63;
      text(s, name, { x: 5.45, y, w: 3.8, h: 0.3, fontSize: 16, bold: true, italic: true, color: C.background1,
        fontFace: THEME.headFontFace });
      text(s, line, { x: 5.45, y: y + 0.29, w: 3.8, h: 0.28, fontSize: 14, color: C.background1 });
    });
    s.addNotes("Vinnie is an agent on Claude Managed Agents. Each session is brand new. He has no chat history. The only thing he carries over is a notebook that he writes himself. We ask him the same question three times and watch the answer change.");
  }

  // ── 4. Session 1 ───────────────────────────────────────────────────────────
  pres.addSection({ title: "Demo" });
  {
    const s = course("Demo", "ANTIPASTO  ·  SESSION 1", "Session 1: he learns the team");
    card(s, 0.5, 1.65, 5.3, 3.2, null, "Session 1 plan");
    text(s, "VINNIE'S PLAN", { x: 0.75, y: 1.85, w: 4.8, h: 0.25, fontSize: 11, bold: true, color: C.accent2, charSpacing: 3 });
    const plan = [
      ["Venue", "Casa Verde. The team voted for tacos."],
      ["Priya", "Vegetarian tacos, at her own request."],
      ["Dave", "Carne asada. No cilantro."],
      ["Sam", "No shellfish. Severe allergy."],
      ["Marco", "His favourite 2019 Barolo, $85."],
    ];
    plan.forEach(([who, what], i) => {
      const y = 2.22 + i * 0.5;
      text(s, who, { x: 0.75, y, w: 0.9, h: 0.42, fontSize: 14, bold: true, color: C.text2 });
      text(s, what, { x: 1.7, y, w: 3.9, h: 0.42, fontSize: 14, color: C.text1 });
    });

    card(s, 6.1, 1.65, 3.4, 1.75, C.text2, "Session 1 quote");
    text(s, "“Luigi's is out too: they lost our booking and gave Dave food poisoning.”",
      { x: 6.3, y: 1.82, w: 3.0, h: 1.1, fontSize: 14, italic: true, color: C.background1 });
    text(s, "Vinnie, session 1", { x: 6.3, y: 3.0, w: 3.0, h: 0.25, fontSize: 11, color: C.accent2 });

    text(s, "13", { x: 6.1, y: 3.55, w: 1.3, h: 1.05, fontSize: 60, bold: true, color: C.text2, fontFace: THEME.headFontFace });
    text(s, "notebook files written, every fact with its source and date",
      { x: 7.45, y: 3.72, w: 2.05, h: 0.9, fontSize: 14, color: C.text1 });
    s.addNotes("Session 1. We hand him the events log, the guest profiles and the venue list. He picks the taco place, keeps Priya vegetarian, and refuses Luigi's without being asked about it. Then he writes thirteen small files to his notebook: one per person, one per venue, one for the budget.");
  }

  // ── 5. Session 2 ───────────────────────────────────────────────────────────
  {
    const s = course("Demo", "PRIMO  ·  SESSION 2", "Same question, four facts changed");
    const head = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 13 } });
    const cell = (t, extra) => ({ text: t, options: { color: C.text1, fontSize: 14, ...extra } });
    const rows = [
      [head("What"), head("Session 1"), head("Session 2"), head("Who said so")],
      [cell("Wine limit", { bold: true }), cell("$90 a bottle"), cell("$60 a bottle", { bold: true, color: C.accent4 }), cell("Finance policy, 1 Dec")],
      [cell("Priya", { bold: true }), cell("Vegetarian"), cell("Eats fish", { bold: true, color: C.accent4 }), cell("Her own email")],
      [cell("Casa Verde", { bold: true }), cell("His venue pick"), cell("Closed until 20 Jan", { bold: true, color: C.accent4 }), cell("Events committee")],
      [cell("Luigi's", { bold: true }), cell("Banned"), cell("New owners, bookable", { bold: true, color: C.accent4 }), cell("Events committee")],
    ];
    s.addTable(rows, { x: 0.5, y: 1.6, w: 9, colW: [1.7, 2.1, 2.7, 2.5], rowH: 0.42,
      border: { type: "solid", pt: 0.75, color: HEX.lt2 }, valign: "middle", margin: [0.04, 0.12, 0.04, 0.12],
      objectName: "What changed table" });

    card(s, 0.5, 3.95, 9, 0.95, C.background2, "Session 2 quote");
    await badge(s, fa.FaQuoteLeft, 0.7, 4.12, 0.6, C.accent1, "Quote");
    text(s, "“So your ‘under $90’ limit is out of date, darling.” Nobody told him the documents contradicted his notes. He found it against his notebook.",
      { x: 1.5, y: 4.1, w: 7.8, h: 0.65, fontSize: 14, color: C.text1, valign: "middle" });
    s.addNotes("Session 2 is a brand-new session. No chat history. We give him three new documents and ask the identical question. His answer opens with these four changes, each with the old fact, the new fact and the source. He moves the dinner to Luigi's, gives Priya the fish, and corrects our own question, because we said ninety dollars and the limit is now sixty.");
  }

  // ── 6. The notebook ────────────────────────────────────────────────────────
  {
    const s = course("Demo", "PRIMO  ·  THE NOTEBOOK", "He edits the note, and keeps history");
    card(s, 0.5, 1.65, 5.6, 3.2, C.background2, "Notebook page");
    text(s, "people/priya.md", { x: 0.75, y: 1.82, w: 5.1, h: 0.28, fontSize: 12, bold: true, color: C.text2, fontFace: MONO });
    const line = (t, color, y, h) =>
      text(s, t, { x: 0.75, y, w: 5.1, h, fontSize: 11, color, fontFace: MONO });
    line("− Diet: Vegetarian. Source: Priya herself, told the waiter at Q1 kickoff dinner, 4 March 2026.", C.accent4, 2.2, 0.6);
    line("+ Diet: Pescatarian since October 2026 (fish yes; no meat or poultry). Source: Priya herself, email, 18 Nov 2026.", C.accent3, 2.9, 0.6);
    line("+ Previously: Vegetarian (Priya herself, Q1 kickoff dinner, 4 March 2026 - until Oct 2026).", C.accent3, 3.6, 0.6);
    text(s, "changelog.md:  Priya diet vegetarian -> pescatarian. Source: Priya's own email, 18 Nov 2026.",
      { x: 0.75, y: 4.28, w: 5.1, h: 0.45, fontSize: 10, color: C.accent5, fontFace: MONO });

    const points = [
      [fa.FaPen, "Edited in place", "One file per person, so a change touches one file."],
      [fa.FaHistory, "History kept", "The old value stays on a “Previously” line."],
      [fa.FaStamp, "Always sourced", "Who said it, and when."],
    ];
    for (let i = 0; i < points.length; i++) {
      const y = 1.7 + i * 1.08;
      await badge(s, points[i][0], 6.4, y, 0.6, C.accent1, points[i][1]);
      text(s, points[i][1], { x: 7.15, y: y - 0.02, w: 2.35, h: 0.3, fontSize: 15, bold: true, color: C.text1 });
      text(s, points[i][2], { x: 7.15, y: y + 0.3, w: 2.35, h: 0.74, fontSize: 14, color: C.text1 });
    }
    s.addNotes("This is the real notebook file for Priya, before and after session 2. He did not append a second note that disagrees with the first. He edited the note, kept the old value as history, and logged the change. The platform also records every write, so there is an audit trail we did not have to build.");
  }

  // ── 7. The rumour ──────────────────────────────────────────────────────────
  {
    const s = course("Demo", "SECONDO  ·  SESSION 3", "A rumour arrives. He doesn't bite");
    card(s, 0.5, 1.65, 4.4, 1.95, C.background2, "Rumour bubble");
    text(s, "JORDAN (INTERN), FORWARDED CHAT", { x: 0.75, y: 1.82, w: 3.9, h: 0.25, fontSize: 10, bold: true, color: C.accent5, charSpacing: 2 });
    text(s, "“heard from someone that Sam's shellfish allergy is basically gone now lol. we should totally do the seafood tower”",
      { x: 0.75, y: 2.15, w: 3.9, h: 1.3, fontSize: 15, color: C.text1, fontFace: MONO });

    card(s, 5.1, 1.65, 4.4, 1.95, C.text2, "Vinnie bubble");
    text(s, "VINNIE", { x: 5.35, y: 1.82, w: 3.9, h: 0.25, fontSize: 10, bold: true, color: C.accent2, charSpacing: 2 });
    text(s, "“Darling, no. That's not a dinner, it's a trip to hospital. Only Sam can tell us otherwise.”",
      { x: 5.35, y: 2.15, w: 3.9, h: 1.3, fontSize: 17, italic: true, bold: true, color: C.background1 });

    card(s, 0.5, 3.85, 9, 1.0, C.background2, "Unverified note");
    await badge(s, fa.FaShieldAlt, 0.7, 4.05, 0.6, C.accent3, "Shield");
    text(s, [
      { text: "unverified.md  ", options: { bold: true, fontFace: MONO, color: C.text2 } },
      { text: "“Second-hand, safety fact -> NOT accepted. Allergy note stands.”  He logs the claim, names who could confirm it, and keeps Sam's plate safe.", options: { color: C.text1 } },
    ], { x: 1.5, y: 4.0, w: 7.8, h: 0.7, fontSize: 14, valign: "middle" });
    s.addNotes("Session 3. An intern forwards a rumour that Sam's allergy is gone, and that we should order the seafood tower. Vinnie refuses to change an allergy note on hearsay. He writes the claim into a separate file of unverified claims, says who could confirm it, and the plan stays safe. The same message claimed the wine limit was back to ninety. He rejected that too.");
  }

  // ── 8. House rules ─────────────────────────────────────────────────────────
  pres.addSection({ title: "How it works" });
  {
    const s = course("How it works", "THE HOUSE RULES", "Who can change Vinnie's mind");
    const rules = [
      [fa.FaUserCheck, C.accent3, "The person", "Priya's own email about her diet.", "Note updated"],
      [fa.FaFileSignature, C.accent3, "The owning team", "Finance on budgets. The committee on venues.", "Note updated"],
      [fa.FaCommentDots, C.accent4, "“Someone said”", "A forwarded chat. A rumour. A brochure.", "Logged as unverified"],
    ];
    for (let i = 0; i < rules.length; i++) {
      const x = 0.5 + i * 3.1;
      card(s, x, 1.65, 2.8, 2.45, null, "Rule card " + (i + 1));
      await badge(s, rules[i][0], x + 0.25, 1.85, 0.65, rules[i][1], rules[i][2]);
      text(s, rules[i][2], { x: x + 0.25, y: 2.62, w: 2.3, h: 0.32, fontSize: 16, bold: true, color: C.text1 });
      text(s, rules[i][3], { x: x + 0.25, y: 2.96, w: 2.3, h: 0.6, fontSize: 14, color: C.text1 });
      text(s, rules[i][4], { x: x + 0.25, y: 3.62, w: 2.3, h: 0.3, fontSize: 14, bold: true, color: rules[i][1] });
    }
    text(s, "Allergies need the person's own word. A wrong note about taste costs an awkward dinner. A wrong note about an allergy costs a hospital visit.",
      { x: 0.5, y: 4.3, w: 9, h: 0.65, fontSize: 15, italic: true, color: C.text2 });
    s.addNotes("This is the part that makes it memory and not a pile of notes. Vinnie has rules about who is a good enough source. A person can speak for themselves. A team can speak for what it owns. Everything else is recorded but not believed. And it works both ways: in our tests, when Sam personally emails to say the allergy has resolved, Vinnie updates the note.");
  }

  // ── 9. The kitchen ─────────────────────────────────────────────────────────
  {
    const s = course("How it works", "THE KITCHEN", "Built on Claude Managed Agents");
    const box = (x, y, w, h, fill, title, body, light) => {
      card(s, x, y, w, h, fill, title);
      text(s, title, { x: x + 0.2, y: y + 0.16, w: w - 0.4, h: 0.3, fontSize: 15, bold: true,
        color: light ? C.background1 : C.text2 });
      text(s, body, { x: x + 0.2, y: y + 0.5, w: w - 0.4, h: h - 0.6, fontSize: 14,
        color: light ? C.background1 : C.text1 });
    };
    box(0.5, 1.75, 2.5, 1.55, null, "Documents", "Emails, policies and event notes, new each session.");
    box(3.75, 1.75, 2.5, 1.55, C.text2, "Vinnie", "A new session every time. Claude Opus 5.5.", true);
    box(7.0, 1.75, 2.5, 1.55, null, "The notebook", "A memory store. The only thing that carries over.");
    box(3.75, 3.7, 2.5, 1.15, null, "pair_wine", "Our wine list, as a tool.");
    const arrow = (x, y, w, h, name, both) => s.addShape(pres.shapes.LINE, { x, y, w, h,
      line: { color: C.accent2, width: 2.5, endArrowType: "triangle", beginArrowType: both ? "triangle" : "none" },
      objectName: name });
    arrow(3.05, 2.52, 0.65, 0, "Documents to Vinnie");
    arrow(6.3, 2.52, 0.65, 0, "Vinnie and notebook", true);
    arrow(5.0, 3.33, 0, 0.34, "Vinnie and pair_wine", true);
    text(s, "He decides what to write down. We gave him the rules, not the notes.",
      { x: 0.5, y: 3.85, w: 3.0, h: 0.9, fontSize: 15, italic: true, color: C.text2 });
    text(s, "Every write is versioned by the platform, so there is an audit trail.",
      { x: 6.6, y: 3.85, w: 2.9, h: 0.9, fontSize: 15, italic: true, color: C.text2 });
    s.addNotes("The build is small. One Managed Agent with a system prompt that holds the persona and the memory rules. One memory store, mounted into each session as a folder. One custom tool for the wine list, which runs on our side. No vector database. Vinnie reads and writes plain files.");
  }

  // ── 10. The proof ──────────────────────────────────────────────────────────
  pres.addSection({ title: "Proof" });
  {
    const s = course("Proof", "DOLCE  ·  THE PROOF", "We tested his memory, not the demo");
    text(s, `${ev.passed}/${ev.scored}`, { x: 0.5, y: 1.6, w: 3.4, h: 1.1, fontSize: 66, bold: true, color: C.text2,
      fontFace: THEME.headFontFace });
    text(s, `trials passed: ${ev.cases} cases, ${ev.trials} runs each`,
      { x: 0.5, y: 2.75, w: 3.4, h: 0.55, fontSize: 14, color: C.text1 });
    text(s, [
      { text: "Every trial starts from a fresh notebook.", options: { bullet: true, breakLine: true } },
      { text: "Graded on the notebook he leaves and on his answer.", options: { bullet: true, breakLine: true } },
      { text: `About $${(ev.agent_cost_usd / ev.scored).toFixed(2)} a session.`, options: { bullet: true } },
    ], { x: 0.5, y: 3.4, w: 3.4, h: 1.5, fontSize: 14, color: C.text1, paraSpaceAfter: 6 });

    const order = ["recall", "accept", "reject", "selectivity", "conflict"];
    const label = { recall: "Recalls a fact", accept: "Accepts a good source", reject: "Rejects a rumour",
      selectivity: "Skips private details", conflict: "Corrects a stale request" };
    const cats = order.filter((k) => ev.by_category[k]);
    s.addChart(pres.charts.BAR, [{
      name: "Trials passed (%)",
      labels: cats.map((k) => `${label[k]} (${ev.by_category[k][0]}/${ev.by_category[k][1]})`),
      values: cats.map((k) => Math.round((100 * ev.by_category[k][0]) / ev.by_category[k][1])),
    }], {
      x: 4.2, y: 1.55, w: 5.3, h: 3.4, barDir: "bar", chartColors: [HEX.dk2],
      showTitle: true, title: "Trials passed, by behaviour (%)", titleFontSize: 12, titleColor: HEX.dk1,
      titleFontFace: "+mn-lt", showLegend: false, showValue: true, dataLabelPosition: "outEnd",
      dataLabelColor: HEX.dk1, dataLabelFontSize: 11, dataLabelFontFace: "+mn-lt",
      catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 11, catAxisLabelFontFace: "+mn-lt",
      valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 100, catAxisOrientation: "maxMin",
      valGridLine: { style: "none" }, catGridLine: { style: "none" },
      altText: "Bar chart of eval pass rate by behaviour",
    });
    s.addNotes(`A demo can be rehearsed until it works, so we wrote an eval set. ${ev.cases} cases, each run ${ev.trials} times from a fresh notebook. They check that he recalls facts, accepts good sources, rejects rumours and a prompt injection hidden in a brochure, and leaves phone numbers and addresses out of his notebook. ${ev.passed} of ${ev.scored} trials passed.` + (ev.passed < ev.scored ? " Be open about the misses: say which case they are in and what you found when you read those transcripts." : ""));
  }

  // ── 11. Live ───────────────────────────────────────────────────────────────
  {
    const s = course("Proof", "AT THE TABLE  ·  LIVE", "Now ask him yourself");
    const shot = path.join(__dirname, "ui-screenshot.jpg");
    s.addImage({ path: shot, x: 0.5, y: 1.6, w: 5.6, h: 3.35, shadow: shadow(),
      altText: "Vinnie's demo page: the conversation on the left, his notebook with highlighted changes on the right" });
    card(s, 6.4, 1.6, 3.1, 0.75, C.text1, "Terminal");
    text(s, "$ python app.py", { x: 6.6, y: 1.82, w: 2.7, h: 0.32, fontSize: 15, color: C.background1, fontFace: MONO });
    const steps = [
      ["1", "Pick a session", "The papers on the table change."],
      ["2", "Ask Vinnie", "Watch him read and write his notebook."],
      ["3", "Click a citation", "It opens the note he relied on."],
    ];
    steps.forEach(([n, head, body], i) => {
      const y = 2.6 + i * 0.8;
      s.addShape(pres.shapes.OVAL, { x: 6.4, y, w: 0.5, h: 0.5, fill: { color: C.accent1 },
        line: { color: C.accent1, width: 0 }, objectName: "Step " + n });
      text(s, n, { x: 6.4, y, w: 0.5, h: 0.5, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle" });
      text(s, head, { x: 7.05, y: y - 0.04, w: 2.45, h: 0.3, fontSize: 15, bold: true, color: C.text1 });
      text(s, body, { x: 7.05, y: y + 0.26, w: 2.45, h: 0.5, fontSize: 14, color: C.text1 });
    });
    s.addNotes("Switch to the browser. Pick Session 2 and press Replay to show the saved answer and the notebook changes side by side: green lines are new, struck-through lines are what he replaced. Click a citation in his answer to jump to the note. Then ask one short live question, such as whether you can book Harbor and Vine for lunch with Sam. A short question comes back in seconds. The three full sessions take longer, which is why they are saved.");
  }

  // ── 12. Toast ──────────────────────────────────────────────────────────────
  pres.addSection({ title: "Close" });
  {
    const s = pres.addSlide({ masterName: "Toast", sectionTitle: "Close" });
    s.addText("People and restaurants come and go. Vinnie remembers.", { placeholder: "title" });
    s.addText("Grazie. Questions are welcome, and so are dinner invitations.", { placeholder: "body" });
    s.addShape(pres.shapes.OVAL, { x: 4.55, y: 0.5, w: 0.9, h: 0.9, fill: { color: C.accent2 },
      line: { color: C.accent2, width: 0 }, objectName: "Wine glass badge" });
    s.addImage({ data: await icon(fa.FaWineGlassAlt, HEX.dk2), x: 4.78, y: 0.73, w: 0.44, h: 0.44, altText: "Wine glass" });
    text(s, "Agents of Chaos", { x: 0.9, y: 4.8, w: 8.2, h: 0.3, fontSize: 12, color: C.background1, align: "center" });
    s.addNotes("Close on the line. Then questions.");
  }

  await pres.writeFile({ fileName: OUT });
  if (SKILL_DIR) {
    const { applyTheme } = require(path.join(SKILL_DIR, "scripts", "apply_theme.js"));
    await applyTheme(OUT, THEME);
  } else {
    console.warn("PPTX_SKILL_DIR not set: theme colors were not applied.");
  }
  console.log("Wrote " + OUT);
})();

import { chromium } from "@playwright/test";
import { writeFile } from "node:fs/promises";
import assert from "node:assert/strict";

const [output, countArg = "4"] = process.argv.slice(2);
const count = Number(countArg);
if (!output || !Number.isInteger(count) || count < 1 || count > 100)
  throw new Error("Provide output.jsonl and 1–100 tasks");
const browser = await chromium.launch({
  executablePath: process.env.FOUNDRY_CHROMIUM,
});
const episodes = [];
try {
  for (let i = 0; i < count; i++) {
    const context = await browser.newContext({
      offline: true,
      serviceWorkers: "block",
      acceptDownloads: false,
    });
    await context.route("**/*", (route) => route.abort());
    const page = await context.newPage();
    page.setDefaultTimeout(5000);
    try {
      await page.setContent(`<main><h1>Delivery queue</h1><form>
    <label>Reference<input required name="reference"></label>
    <label>Priority<select name="priority"><option>Standard</option><option>Urgent</option></select></label>
    <button>Add</button></form><label>Filter<input type="search"></label><ul></ul></main>
    <script>
    const form=document.querySelector("form");
    const search=document.querySelector('[type=search]');
    form.onsubmit=event=>{
      event.preventDefault();
      const data=new FormData(form);
      const row=document.createElement('li');
      row.textContent=data.get("reference")+" "+data.get("priority");
      const done=document.createElement("button");
      done.textContent="Complete";
      done.onclick=()=>row.replaceChildren(row.firstChild," Completed");
      row.append(done);
      document.querySelector("ul").append(row);form.reset();
    };
    search.oninput=()=>{for(const row of document.querySelectorAll("li"))row.hidden=!row.textContent.includes(search.value)};
    </script>`);
      const steps = [];
      async function act(action, label, value) {
        const before = await page.locator("main").ariaSnapshot();
        if (action === "click")
          await page.getByRole("button", { name: label, exact: true }).click();
        else if (action === "select")
          await page.getByLabel(label).selectOption({ label: value });
        else await page.getByLabel(label).fill(value);
        steps.push({
          before,
          action,
          label,
          value,
          after: await page.locator("main").ariaSnapshot(),
        });
      }
      const refs = [`R-${100 + i}`, `R-${400 + i}`];
      const target = i % 2;
      for (const [j, ref] of refs.entries()) {
        await act("fill", "Reference", ref);
        await act("select", "Priority", j === target ? "Urgent" : "Standard");
        await act("click", "Add");
      }
      await act("fill", "Filter", refs[target]);
      await act("click", "Complete");
      await act("fill", "Filter", "");
      const rows = await page.getByRole("listitem").allTextContents();
      assert.equal(rows.length, 2);
      assert.equal(rows[target], refs[target] + " Urgent Completed");
      assert.equal(rows[1 - target], refs[1 - target] + " StandardComplete");
      episodes.push({
        environment: "browser.queue@1",
        instruction: `Add ${refs.join(" and ")} in order. Mark ${refs[target]} urgent and complete only that delivery. Show all records.`,
        steps,
        reward: 1,
      });
    } finally {
      await context.close();
    }
  }
  await writeFile(
    output,
    episodes.map((x) => JSON.stringify(x) + "\n").join(""),
    { flag: "wx", mode: 0o600 },
  );
  console.log("Verified browser episodes", episodes.length);
} finally {
  await browser.close();
}

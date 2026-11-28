import { api } from "../api/workbench.js";
import { errorText, field } from "../components/common/fields.js";
import { empty, pageHeading, section } from "../components/common/panel.js";
import { resultTable } from "../components/common/table.js";
import { ErrataStates } from "../constants/states.js";
import { submit } from "../hooks/submit.js";
import { el } from "../utils/dom.js";
import { cell, download, time } from "../utils/format.js";

function reviewForm(id, saved) {
  const form = el("form", {id: "review-form"},
    field("复核意见", el("textarea", {name: "note", required: true, minlength: 3, maxlength: 500, rows: 3})),
    errorText(), el("button", {type: "submit"}, "签署复核"));
  submit(form, async values => saved(await api.submitReview(id, {note: values.get("note")})));
  return form;
}

function signature(review) {
  return el("div", {"data-testid": "reviewed", class: "signature"},
    el("strong", {}, `已签署 · ${review.actor}`), el("p", {}, review.note), el("time", {}, time(review.created_at)));
}

function stateBadge(label) {
  const value = Object.keys(ErrataStates).find(key => ErrataStates[key] === label) || "valid";
  return el("span", {class: `status state-${value}`, "data-state": value}, label);
}

function explanationList(explanations) {
  if (!explanations.length) return empty("本轮没有挂起、撤销或恢复的条目。");
  return el("div", {class: "stack", "data-testid": "explanations"},
    explanations.map(item => el("div", {class: "explanation"},
      stateBadge(item.label), el("strong", {}, `#${item.seq}`), el("p", {}, item.reason))));
}

async function acceptanceView(caseId, size) {
  const pages = [];
  let cursor = null;
  let data;
  do {
    data = await api.acceptance(caseId, cursor, size);
    pages.push({number: pages.length + 1, ...data});
    cursor = data.next;
  } while (cursor && pages.length < 50);
  return {pages, explanations: pages[0]?.explanations || [], water: data.water};
}

export async function evidencePage(config, user, route) {
  const runs = (await api.runs()).filter(item => item.status === "done");
  const run = route.id ? await api.run(route.id) : runs[0];
  if (!run?.result) return el("div", {class: "page"},
    pageHeading(config.modules[3], null), empty("成功执行一个批次后可以查看、签核和下载证据。"),
    el("a", {href: "#runs"}, config.modules[2]));

  const review = await api.review(run.id);
  const issue = errorText();
  const button = el("button", {type: "button", onclick: async () => {
    button.disabled = true;
    issue.textContent = "";
    try {
      await download(await api.export(run.id), `evidence-${run.id}.json`);
    } catch (error) {
      issue.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  }}, "导出证据");
  const signing = el("div", {});
  signing.append(review ? signature(review) : user.role === "reviewer" ?
    reviewForm(run.id, data => signing.replaceChildren(signature(data))) : empty("待复核员签署。"));
  const options = el("select", {"aria-label": "选择已完成的批次", onchange: event => {
    location.hash = `evidence/${event.target.value}`;
  }}, runs.map(item => el("option", {value: item.id, selected: item.id === run.id}, `#${item.id} ${item.case_title}`)));

  let traffic;
  try {
    traffic = await acceptanceView(run.case_id, run.parameter);
  } catch (error) {
    traffic = {error: error.message};
  }

  const pager = traffic.error ? empty(traffic.error) : el("div", {class: "stack", "data-testid": "acceptance"},
    traffic.pages.map(page => el("div", {class: "acceptance-page"},
      el("h3", {}, `第 ${page.number} 页 · 水位 ${page.water}`),
      page.rows.length ? resultTable(page.rows.map(row => ({
        流水: row.seq, 签发: row.issue_date, 海图: row.chart, 勘误: row.notice,
        状态: ErrataStates[row.status] || row.status, 缘由: row.reason,
      }))) : empty("本页没有有效勘误。"))));

  return el("div", {class: "page evidence"},
    pageHeading(config.modules[3], run.case_title, button),
    issue, options,
    el("section", {class: "feature evidence-summary"}, el("div", {}, el("h2", {}, "批次判定"), el("p", {}, run.result.summary)),
      el("details", {}, el("summary", {}, "证据摘要"), el("code", {}, run.digest))),
    el("dl", {class: "metrics"}, Object.entries(run.result.metrics).map(([label, value]) =>
      el("div", {}, el("dt", {}, label), el("dd", {}, cell(value))))),
    section("有效勘误翻页", pager),
    section("挂起、撤销与恢复缘由", traffic.error ? empty("暂无可列示的缘由。") : explanationList(traffic.explanations)),
    section("复核签署", signing));
}

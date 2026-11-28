export const States = Object.freeze({
  queued: "等待执行", done: "已完成", failed: "执行失败",
});

export const ErrataStates = Object.freeze({
  valid: "有效", revoked: "撤销", suspended: "挂起", cycle: "待核对", restored: "恢复",
});

export const Actions = Object.freeze({
  create_case: "登记资料", enqueue: "提交执行", done: "执行完成", failed: "执行失败",
  review: "复核签署", backfill: "补录收录",
});

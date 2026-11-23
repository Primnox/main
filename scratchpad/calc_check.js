var vals={"c-users":10000,"c-conv":3,"c-price":299,"c-free":15,"c-use":20,"c-fx":88,"c-fee":2.5};var els={};
var document={getElementById:function(id){return els[id]||(els[id]={value:vals[id],addEventListener:function(){},set textContent(t){this.t=t},set innerHTML(h){this.h=h}})}};

(function () {
  // Per-unit model costs in dollars, DeepSeek V4.1 Flash ($0.05 in / $0.199 out per 1M)
  // and Qwen 3.7 Plus for the smarter model ($0.32 / $1.28), at the assumed token sizes.
  var COST = { chat: 0.0003995, task: 0.003398, smart: 0.00256 };
  var PRO_LIMIT = 3000 * COST.chat + 300 * COST.task + 300 * COST.smart;
  var ids = ["c-users", "c-conv", "c-price", "c-free", "c-use", "c-fx", "c-fee"];
  function val(id) {
    var x = parseFloat(document.getElementById(id).value);
    return isFinite(x) && x >= 0 ? x : 0;
  }
  function rupees(usd, fx) {
    var n = Math.round(usd * fx);
    return (n < 0 ? "−₹" : "₹") + Math.abs(n).toLocaleString("en-IN");
  }
  function dollars(usd) {
    return (usd < 0 ? "−$" : "$") + Math.abs(usd).toLocaleString("en-US", { maximumFractionDigits: 0 });
  }
  function put(id, usd, fx) {
    document.getElementById(id).innerHTML = rupees(usd, fx) + "<small>" + dollars(usd) + "</small>";
  }
  function calc() {
    var users = val("c-users"), conv = Math.min(val("c-conv"), 100) / 100, price = val("c-price");
    var perDay = val("c-free"), use = Math.min(val("c-use"), 100) / 100, fx = val("c-fx") || 1, fee = val("c-fee") / 100;
    var pro = users * conv, free = users - pro;
    var revenue = pro * price / fx;
    var freeCost = free * perDay * 30 * COST.chat * use;
    var proCost = pro * PRO_LIMIT * use;
    var fees = revenue * fee;
    var profit = revenue - freeCost - proCost - fees;
    document.getElementById("o-pro").textContent = Math.round(pro).toLocaleString("en-IN");
    put("o-rev", revenue, fx);
    put("o-free", freeCost, fx);
    put("o-procost", proCost, fx);
    put("o-fees", fees, fx);
    put("o-profit", profit, fx);
    var out = document.getElementById("o-profit");
    out.className = profit >= 0 ? "good" : "bad";
    var share = revenue > 0 ? Math.round(100 * freeCost / revenue) : 0;
    document.getElementById("o-note").textContent = revenue > 0
      ? "The free tier's model cost is " + share + "% of Pro revenue."
      : "No Pro revenue at these inputs.";
  }
  ids.forEach(function (id) { document.getElementById(id).addEventListener("input", calc); });
  calc();
})();

console.log('profit', els['o-profit'].h, '| pro', els['o-pro'].t, '|', els['o-note'].t);
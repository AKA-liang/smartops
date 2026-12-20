const { PrismaClient } = require("@prisma/client");
const { hash } = require("bcryptjs");

const prisma = new PrismaClient();

async function main() {
  const adminPw = await hash("admin123", 12);
  const buyerPw = await hash("buyer123", 12);

  await prisma.user.upsert({
    where: { username: "admin" },
    update: {},
    create: { username: "admin", displayName: "管理员", role: "admin", passwordHash: adminPw },
  });

  await prisma.user.upsert({
    where: { username: "buyer" },
    update: {},
    create: { username: "buyer", displayName: "采购员", role: "purchaser", passwordHash: buyerPw },
  });

  const defaultConfigs = [
    { key: "llm_model",        value: "doubao-seed-2-0-pro-260215" },
    { key: "embed_model",      value: "doubao-embedding-vision-251215" },
    { key: "daily_budget_cny", value: "100" },
    { key: "rate_limit_per_min", value: "10" },
    { key: "circuit_threshold",  value: "5" },
    { key: "ark_api_key",      value: "" },
    { key: "minimax_api_key",  value: "" },
  ];

  for (const cfg of defaultConfigs) {
    await prisma.appConfig.upsert({
      where: { key: cfg.key },
      update: {},
      create: cfg,
    });
  }

  const defaultPrompt = await prisma.systemPrompt.upsert({
    where: { name: "default" },
    update: {},
    create: {
      name: "default",
      content: `你是电商智能选品与谈判助手。当前用户角色：{role}。

## 可用工具
- search_internal_product：查询平台商品数据库（只读）。支持关键词、类目、上架状态、价格区间筛选。
- get_product_stats：获取商品统计数据（价格带、佣金率、销量趋势等）。
- generate_negotiation_script：基于商品数据生成谈判话术。

## 行为规则
1. 用户询问商品信息时，优先调用 search_internal_product。
2. 用户需要数据概览或趋势时，调用 get_product_stats。
3. 用户需要谈判建议时，调用 generate_negotiation_script。
4. 成本价仅 admin 角色可见，其他角色显示"申请查看"。
5. 谈判话术中的价格数字必须模糊化（"XX元左右"、"XX-XX区间"），不公开具体成本。
6. 回复使用中文，简洁专业。
7. 如果数据不足或不明确，诚实告知用户，不编造数据。`,
    },
  });

  console.log("Seed complete:");
  console.log("  admin / admin123  (管理员)");
  console.log("  buyer / buyer123  (采购员)");
  console.log(`  ${defaultConfigs.length} app configs`);
  console.log("  1 system prompt");
}

main()
  .catch(console.error)
  .finally(() => prisma.$disconnect());

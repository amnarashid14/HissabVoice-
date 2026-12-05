export type UiLang = "en" | "ur";

export function formatPKR(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || !Number.isFinite(amount)) {
    return "Rs 0";
  }
  const formatted = new Intl.NumberFormat("en-PK", {
    maximumFractionDigits: 0,
  }).format(Math.round(amount));
  return `Rs ${formatted}`;
}

export function formatQty(qty: number): string {
  return Number.isInteger(qty) ? String(qty) : qty.toFixed(2).replace(/\.?0+$/, "");
}

export const UI_COPY: Record<
  UiLang,
  {
    appName: string;
    navHome: string;
    navStock: string;
    navMic: string;
    navHistory: string;
    navSettings: string;
    demoModeBanner: string;
    aajKaHisaab: string;
    todaySales: string;
    todayPurchases: string;
    estimatedProfit: string;
    totalProducts: string;
    inventoryValue: string;
    lowStock: string;
    lowStockAlerts: string;
    allStockHealthy: string;
    recentTransactions: string;
    noTransactionsYet: string;
    micPromptTitle: string;
    micPromptSub: string;
    tapToSpeak: string;
    tapToStop: string;
    processing: string;
    typeCommandLabel: string;
    typeCommandPlaceholder: string;
    parseCommand: string;
    confirmAll: string;
    confirmSelected: string;
    cancel: string;
    speakAgain: string;
    stockPageTitle: string;
    addProduct: string;
    manualEntry: string;
    searchPlaceholder: string;
    allCategories: string;
    lowStockOnly: string;
    historyTitle: string;
    settingsTitle: string;
    languageLabel: string;
    themeLabel: string;
    logout: string;
    voiceBadge: string;
    manualBadge: string;
  }
> = {
  en: {
    appName: "Hisaab Voice",
    navHome: "Home",
    navStock: "Stock",
    navMic: "Mic",
    navHistory: "History",
    navSettings: "Settings",
    demoModeBanner: "DEMO MODE — Using deterministic local voice parser",
    aajKaHisaab: "Aaj ka Hisaab (Today)",
    todaySales: "Today's Sales",
    todayPurchases: "Today's Purchases",
    estimatedProfit: "Est. Profit",
    totalProducts: "Products",
    inventoryValue: "Stock Value",
    lowStock: "Low Stock",
    lowStockAlerts: "Low Stock Alerts",
    allStockHealthy: "All stock levels look healthy!",
    recentTransactions: "Recent Activity",
    noTransactionsYet: "No transactions recorded yet.",
    micPromptTitle: "Speak Your Hisaab",
    micPromptSub: "Dictate purchases, sales, or check stock in Urdu, Roman Urdu, or English",
    tapToSpeak: "Tap to Speak",
    tapToStop: "Tap to Stop",
    processing: "Processing...",
    typeCommandLabel: "Or Type / Edit Command",
    typeCommandPlaceholder: "e.g. Aaj 10 kilo aata khareeda, 2000 rupay ka",
    parseCommand: "Review Command",
    confirmAll: "Confirm All",
    confirmSelected: "Confirm Selected",
    cancel: "Cancel",
    speakAgain: "Speak Aloud",
    stockPageTitle: "Inventory & Stock",
    addProduct: "Add Product",
    manualEntry: "Manual Entry",
    searchPlaceholder: "Search by name or Urdu alias...",
    allCategories: "All",
    lowStockOnly: "Low Stock",
    historyTitle: "Hisaab History",
    settingsTitle: "Shop Settings",
    languageLabel: "App Language",
    themeLabel: "Appearance",
    logout: "Log Out",
    voiceBadge: "Voice",
    manualBadge: "Manual",
  },
  ur: {
    appName: "حساب وائس",
    navHome: "ہوم",
    navStock: "اسٹاک",
    navMic: "مائیک",
    navHistory: "تاریخ",
    navSettings: "سیٹنگز",
    demoModeBanner: "ڈیمو موڈ — مقامی وائس پارسر فعال ہے",
    aajKaHisaab: "آج کا حساب",
    todaySales: "آج کی فروخت",
    todayPurchases: "آج کی خریداری",
    estimatedProfit: "اندازاً منافع",
    totalProducts: "کل اشیاء",
    inventoryValue: "اسٹاک کی مالیت",
    lowStock: "کم اسٹاک",
    lowStockAlerts: "کم اسٹاک الرٹس",
    allStockHealthy: "تمام اشیاء کا اسٹاک مناسب ہے!",
    recentTransactions: "حالیہ لین دین",
    noTransactionsYet: "ابھی تک کوئی لین دین درج نہیں ہوا۔",
    micPromptTitle: "بول کر حساب لکھیں",
    micPromptSub: "اردو، رومن اردو یا انگریزی میں خریداری، فروخت یا اسٹاک پوچھیں",
    tapToSpeak: "بولنے کے لیے دبائیں",
    tapToStop: "روکنے کے لیے دبائیں",
    processing: "پروسیسنگ ہو رہی ہے...",
    typeCommandLabel: "یا لکھ کر / ترمیم کر کے کمانڈ دیں",
    typeCommandPlaceholder: "مثال: آج 10 کلو آٹا خریدا 2000 روپے کا",
    parseCommand: "کمانڈ چیک کریں",
    confirmAll: "سب کنفرم کریں",
    confirmSelected: "منتخب کنفرم کریں",
    cancel: "منسوخ کریں",
    speakAgain: "دوبارہ سنیں",
    stockPageTitle: "اسٹاک اور اشیاء",
    addProduct: "نئی چیز شامل کریں",
    manualEntry: "دستی اندراج",
    searchPlaceholder: "نام یا اردو نام سے تلاش کریں...",
    allCategories: "سب",
    lowStockOnly: "کم اسٹاک",
    historyTitle: "حساب کی تاریخ",
    settingsTitle: "دکان کی سیٹنگز",
    languageLabel: "زبان",
    themeLabel: "تھیم",
    logout: "لاگ آؤٹ",
    voiceBadge: "آواز",
    manualBadge: "دستی",
  },
};

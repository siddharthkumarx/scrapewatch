"""Language packs and seeded text for the factory's pages (ten languages).

The words are everyday shop and news vocabulary; sentences are built from them with a seeded
generator, so a page is the same on every machine. Nothing is copied from a real site.
"""

# ruff: noqa: RUF001 - the language packs hold Cyrillic and other scripts on purpose
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Lang:
    """What a page builder needs to write a page in one language."""

    code: str
    html_lang: str
    legacy_encoding: str  # an encoding other than UTF-8 that sites in this language still use
    words: tuple[str, ...]
    nouns: tuple[str, ...]  # things a shop sells
    nav: tuple[str, ...]
    currency: str  # ISO code
    price: str  # format with {n} for the number
    spaced: bool  # words are separated by spaces
    stop: str  # sentence end
    cookie_bar: str
    accept: str
    reject: str
    no_results: str
    not_found: str
    denied: str
    too_many: str
    sign_in: str
    password: str
    maintenance: str
    verify: str
    add_to_cart: str
    search: str
    results: str
    newsletter: str
    contact: str


_EN_WORDS = (
    "the quality of this range has been checked by our team and every order ships within two "
    "working days with free returns for thirty days while stock lasts in all sizes and colours "
    "our customers rate the fit as true to size and the fabric as soft warm and long lasting"
)
_DE_WORDS = (
    "die Qualität dieser Auswahl wurde von unserem Team geprüft und jede Bestellung wird "
    "innerhalb von zwei Werktagen versendet mit kostenloser Rücksendung für dreißig Tage "
    "solange der Vorrat reicht in allen Größen und Farben unsere Kunden bewerten die Passform "
    "als genau und den Stoff als weich warm und langlebig"
)
_FR_WORDS = (
    "la qualité de cette gamme a été vérifiée par notre équipe et chaque commande est expédiée "
    "sous deux jours ouvrés avec retour gratuit pendant trente jours dans la limite des stocks "
    "disponibles dans toutes les tailles et couleurs nos clients jugent la coupe fidèle et le "
    "tissu doux chaud et durable"
)
_ES_WORDS = (
    "la calidad de esta gama ha sido revisada por nuestro equipo y cada pedido se envía en dos "
    "días laborables con devolución gratuita durante treinta días hasta agotar existencias en "
    "todas las tallas y colores nuestros clientes valoran el ajuste como fiel y el tejido como "
    "suave cálido y duradero"
)
_PT_WORDS = (
    "a qualidade desta gama foi verificada pela nossa equipa e cada encomenda é enviada em dois "
    "dias úteis com devolução gratuita durante trinta dias enquanto durar o stock em todos os "
    "tamanhos e cores os nossos clientes avaliam o corte como fiel e o tecido como macio quente "
    "e duradouro"
)
_RU_WORDS = (
    "качество этой серии проверено нашей командой и каждый заказ отправляется в течение двух "
    "рабочих дней с бесплатным возвратом в течение тридцати дней пока товар есть на складе во "
    "всех размерах и цветах наши покупатели оценивают посадку как точную а ткань как мягкую "
    "тёплую и долговечную"
)
_JA_WORDS = (
    "この 商品 の 品質 は 当店 の スタッフ が 確認 して おり ご注文 は 二営業日 以内 に 発送 "
    "いたします 三十日間 は 返品 無料 です 在庫 が ある 限り 全サイズ 全カラー を ご用意 "
    "お客様 から は サイズ感 が 正確 で 生地 が 柔らかく 暖かく 長持ち する と 評価 されています"
)
_ZH_WORDS = (
    "本 系列 的 质量 已 由 我们 的 团队 检验 每笔 订单 在 两个 工作日 内 发货 三十天 内 "
    "免费 退货 售完 即止 所有 尺码 和 颜色 均有 现货 顾客 评价 版型 合身 面料 柔软 保暖 耐穿"
)
_AR_WORDS = (
    "تم فحص جودة هذه المجموعة من قبل فريقنا ويتم شحن كل طلب خلال يومي عمل مع إرجاع مجاني "
    "لمدة ثلاثين يوما حتى نفاد الكمية بجميع المقاسات والألوان يقيم عملاؤنا المقاس بأنه دقيق "
    "والقماش بأنه ناعم ودافئ ويدوم طويلا"
)
_HI_WORDS = (
    "इस श्रेणी की गुणवत्ता हमारी टीम ने जाँची है और हर ऑर्डर दो कार्य दिवसों में भेजा जाता है "
    "तीस दिनों तक मुफ़्त वापसी के साथ जब तक स्टॉक है सभी आकारों और रंगों में हमारे ग्राहक फिटिंग "
    "को सही और कपड़े को मुलायम गर्म और टिकाऊ बताते हैं"
)

LANGS: dict[str, Lang] = {
    "en": Lang(
        "en", "en", "cp1252", tuple(_EN_WORDS.split()),
        ("wool jumper", "rain jacket", "leather boots", "cotton shirt", "canvas bag",
         "linen trousers", "merino scarf", "trail shoes", "down vest", "denim jacket"),
        ("Home", "New in", "Women", "Men", "Sale", "Stores", "Help", "Account"),
        "USD", "${n}", True, ".",
        "We use cookies to improve your experience on our site.", "Accept all cookies",
        "Reject all", "No products found", "Page not found", "Access denied",
        "Too many requests", "Sign in", "Password", "We are down for maintenance",
        "Verify you are human", "Add to basket", "Search", "results", "Newsletter", "Contact",
    ),
    "de": Lang(
        "de", "de", "iso-8859-15", tuple(_DE_WORDS.split()),
        ("Wollpullover", "Regenjacke", "Lederstiefel", "Baumwollhemd", "Stofftasche",
         "Leinenhose", "Merinoschal", "Trailschuhe", "Daunenweste", "Jeansjacke"),
        ("Startseite", "Neuheiten", "Damen", "Herren", "Sale", "Filialen", "Hilfe", "Konto"),
        "EUR", "{n} €", True, ".",
        "Wir verwenden Cookies, um Ihr Einkaufserlebnis zu verbessern.",
        "Alle Cookies akzeptieren", "Alle ablehnen", "Keine Produkte gefunden",
        "Seite nicht gefunden", "Zugriff verweigert", "Zu viele Anfragen", "Anmelden",
        "Passwort", "Wir führen gerade Wartungsarbeiten durch",
        "Bestätigen Sie, dass Sie ein Mensch sind", "In den Warenkorb", "Suche", "Ergebnisse",
        "Newsletter", "Kontakt",
    ),
    "fr": Lang(
        "fr", "fr", "iso-8859-15", tuple(_FR_WORDS.split()),
        ("pull en laine", "veste de pluie", "bottes en cuir", "chemise en coton", "sac en toile",
         "pantalon en lin", "écharpe mérinos", "chaussures de trail", "gilet en duvet",
         "veste en jean"),
        ("Accueil", "Nouveautés", "Femme", "Homme", "Soldes", "Magasins", "Aide", "Compte"),
        "EUR", "{n} €", True, ".",
        "Nous utilisons des cookies pour améliorer votre expérience sur notre site.",
        "Accepter tous les cookies", "Tout refuser", "Aucun produit trouvé", "Page non trouvée",
        "Accès refusé", "Trop de requêtes", "Se connecter", "Mot de passe",
        "Le site est en maintenance", "Vérifiez que vous êtes humain", "Ajouter au panier",
        "Rechercher", "résultats", "Newsletter", "Contact",
    ),
    "es": Lang(
        "es", "es", "iso-8859-15", tuple(_ES_WORDS.split()),
        ("jersey de lana", "chaqueta de lluvia", "botas de piel", "camisa de algodón",
         "bolso de lona", "pantalón de lino", "bufanda merino", "zapatillas de trail",
         "chaleco de plumas", "chaqueta vaquera"),
        ("Inicio", "Novedades", "Mujer", "Hombre", "Rebajas", "Tiendas", "Ayuda", "Cuenta"),
        "EUR", "{n} €", True, ".",
        "Usamos cookies para mejorar tu experiencia en nuestro sitio.",
        "Aceptar todas las cookies", "Rechazar todo", "No se encontraron productos",
        "Página no encontrada", "Acceso denegado", "Demasiadas solicitudes", "Iniciar sesión",
        "Contraseña", "Estamos en mantenimiento", "Verifica que eres humano",
        "Añadir a la cesta", "Buscar", "resultados", "Boletín", "Contacto",
    ),
    "pt": Lang(
        "pt", "pt-BR", "cp1252", tuple(_PT_WORDS.split()),
        ("camisola de lã", "casaco de chuva", "botas de couro", "camisa de algodão",
         "saco de lona", "calças de linho", "cachecol merino", "sapatilhas de trail",
         "colete de penas", "casaco de ganga"),
        ("Início", "Novidades", "Mulher", "Homem", "Saldos", "Lojas", "Ajuda", "Conta"),
        "BRL", "R$ {n}", True, ".",
        "Usamos cookies para melhorar a sua experiência no nosso site.",
        "Aceitar todos os cookies", "Rejeitar tudo", "Nenhum produto encontrado",
        "Página não encontrada", "Acesso negado", "Demasiados pedidos", "Iniciar sessão",
        "Palavra-passe", "Estamos em manutenção", "Verifique que é humano",
        "Adicionar ao carrinho", "Pesquisar", "resultados", "Newsletter", "Contacto",
    ),
    "ru": Lang(
        "ru", "ru", "cp1251", tuple(_RU_WORDS.split()),
        ("шерстяной свитер", "дождевик", "кожаные ботинки", "хлопковая рубашка",
         "холщовая сумка", "льняные брюки", "шарф из мериноса", "кроссовки для бега",
         "пуховый жилет", "джинсовая куртка"),
        ("Главная", "Новинки", "Женщинам", "Мужчинам", "Распродажа", "Магазины", "Помощь",
         "Кабинет"),
        "RUB", "{n} ₽", True, ".",
        "Мы используем файлы cookie, чтобы сделать сайт удобнее.", "Принять все cookie",
        "Отклонить все", "Товары не найдены", "Страница не найдена", "Доступ запрещён",
        "Слишком много запросов", "Войти", "Пароль", "На сайте ведутся технические работы",
        "Подтвердите, что вы человек", "В корзину", "Поиск", "результатов", "Рассылка",
        "Контакты",
    ),
    "ja": Lang(
        "ja", "ja", "shift_jis", tuple(_JA_WORDS.split()),
        ("ウールセーター", "レインジャケット", "レザーブーツ", "コットンシャツ", "キャンバスバッグ",
         "リネンパンツ", "メリノマフラー", "トレイルシューズ", "ダウンベスト", "デニムジャケット"),
        ("ホーム", "新着", "レディース", "メンズ", "セール", "店舗", "ヘルプ", "アカウント"),
        "JPY", "¥{n}", False, "。",
        "当サイトでは、サービス向上のためにクッキーを使用しています。", "すべてのクッキーを許可",
        "すべて拒否", "商品が見つかりませんでした", "ページが見つかりません",
        "アクセスが拒否されました", "リクエストが多すぎます", "ログイン", "パスワード",
        "ただいまメンテナンス中です", "人間であることを確認してください", "カートに入れる", "検索",
        "件", "メールマガジン", "お問い合わせ",
    ),
    "zh": Lang(
        "zh", "zh-CN", "gb18030", tuple(_ZH_WORDS.split()),
        ("羊毛衫", "防雨夹克", "皮靴", "棉衬衫", "帆布包", "亚麻裤", "美利奴围巾", "越野跑鞋",
         "羽绒背心", "牛仔夹克"),
        ("首页", "新品", "女装", "男装", "特卖", "门店", "帮助", "账户"),
        "CNY", "¥{n}", False, "。",
        "我们使用 Cookie 来改善您的浏览体验。", "接受所有 Cookie", "全部拒绝", "未找到商品",
        "页面未找到", "拒绝访问", "请求过多", "登录", "密码", "网站正在维护中",
        "请验证您是真人", "加入购物车", "搜索", "条结果", "订阅", "联系我们",
    ),
    "ar": Lang(
        "ar", "ar", "cp1256", tuple(_AR_WORDS.split()),
        ("سترة صوف", "معطف مطر", "حذاء جلد", "قميص قطن", "حقيبة قماش", "بنطال كتان",
         "وشاح ميرينو", "حذاء جري", "سترة ريش", "سترة جينز"),
        ("الرئيسية", "الجديد", "نساء", "رجال", "تخفيضات", "المتاجر", "مساعدة", "الحساب"),
        "SAR", "{n} ر.س", True, ".",
        "نستخدم ملفات تعريف الارتباط لتحسين تجربتك على موقعنا.",
        "قبول جميع ملفات تعريف الارتباط", "رفض الكل", "لم يتم العثور على منتجات",
        "الصفحة غير موجودة", "تم رفض الوصول", "طلبات كثيرة جدا", "تسجيل الدخول",
        "كلمة المرور", "الموقع تحت الصيانة", "تحقق من أنك إنسان", "أضف إلى السلة", "بحث",
        "نتيجة", "النشرة البريدية", "اتصل بنا",
    ),
    "hi": Lang(
        "hi", "hi", "utf-8", tuple(_HI_WORDS.split()),
        ("ऊनी स्वेटर", "बरसाती जैकेट", "चमड़े के जूते", "सूती कमीज़", "कैनवास बैग", "लिनन पतलून",
         "मेरिनो स्कार्फ़", "ट्रेल जूते", "डाउन जैकेट", "डेनिम जैकेट"),
        ("होम", "नया", "महिलाएँ", "पुरुष", "सेल", "स्टोर", "सहायता", "खाता"),
        "INR", "₹{n}", True, "।",
        "हम आपके अनुभव को बेहतर बनाने के लिए कुकीज़ का उपयोग करते हैं।", "सभी कुकीज़ स्वीकार करें",
        "सभी अस्वीकार करें", "कोई उत्पाद नहीं मिला", "पृष्ठ नहीं मिला", "पहुँच अस्वीकृत",
        "बहुत अधिक अनुरोध", "साइन इन करें", "पासवर्ड", "साइट रखरखाव में है",
        "पुष्टि करें कि आप इंसान हैं", "कार्ट में डालें", "खोजें", "परिणाम", "न्यूज़लेटर",
        "संपर्क करें",
    ),
}  # fmt: skip

LANG_CODES: tuple[str, ...] = tuple(LANGS)


def sentence(lang: Lang, rng: random.Random, words: int = 12) -> str:
    """One sentence of ``words`` words in the language."""
    picked = [rng.choice(lang.words) for _ in range(words)]
    text = (" " if lang.spaced else "").join(picked)
    return text[:1].upper() + text[1:] + lang.stop


def paragraph(lang: Lang, rng: random.Random, chars: int) -> str:
    """Sentences up to about ``chars`` characters."""
    out: list[str] = []
    size = 0
    while size < chars:
        s = sentence(lang, rng, rng.randint(8, 18))
        out.append(s)
        size += len(s) + 1
    return " ".join(out)


def price(lang: Lang, value: float) -> str:
    """A price as a shop in this language writes it."""
    if lang.currency in ("JPY",):
        number = f"{round(value * 100):,}"
    elif lang.code in ("de", "fr", "es", "pt", "ru"):
        number = f"{value:.2f}".replace(".", ",")
    else:
        number = f"{value:.2f}"
    return lang.price.format(n=number)

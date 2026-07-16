from __future__ import annotations

import argparse
import html
import json
import re
import time
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


MANUAL_TRANSLATIONS: dict[str, dict[str, Any]] = {
    "Elden Ring": {
        "zh": "艾尔登法环",
        "aliases": ["老头环", "法环"],
        "pinyin": ["aierdengfahuan", "laotouhuan", "fahuan"],
    },
    "Elden Ring Nightreign": {
        "zh": "艾尔登法环 黑夜君临",
        "aliases": ["老头环黑夜君临", "法环黑夜"],
        "pinyin": ["aierdengfahuanheiyejunlin", "fahuanheiye"],
    },
    "Black Myth: Wukong": {
        "zh": "黑神话：悟空",
        "aliases": ["黑神话悟空", "黑猴", "悟空"],
        "pinyin": ["heishenhuawukong", "heihou", "wukong"],
    },
    "Cyberpunk 2077": {
        "zh": "赛博朋克 2077",
        "aliases": ["赛博朋克", "2077"],
        "pinyin": ["saibopengke"],
    },
    "Dave The Diver": {
        "zh": "潜水员戴夫",
        "aliases": ["戴夫潜水员"],
        "pinyin": ["qianshuiyuandaifu", "daifuqianshuiyuan"],
    },
    "Dragon Quest III HD-2D Remake": {
        "zh": "勇者斗恶龙 III HD-2D 重制版",
        "aliases": ["勇者斗恶龙3重制版", "DQ3重制版"],
        "pinyin": ["yongzhedouelong"],
    },
    "Resident Evil 4": {
        "zh": "生化危机 4",
        "aliases": ["生化4", "RE4"],
        "pinyin": ["shenghuaweiji"],
    },
    "Resident Evil Requiem": {
        "zh": "生化危机：安魂曲",
        "aliases": ["生化危机9", "RE9"],
        "pinyin": ["shenghuaweijianhunqu"],
    },
    "Hades II": {
        "zh": "哈迪斯 II",
        "aliases": ["哈迪斯2"],
        "pinyin": ["hadisi"],
    },
    "Stardew Valley": {
        "zh": "星露谷物语",
        "aliases": ["星露谷"],
        "pinyin": ["xingluguwuyu", "xinglugu"],
    },
    "The Witcher 3: Wild Hunt": {
        "zh": "巫师 3：狂猎",
        "aliases": ["巫师3", "猎魔人3"],
        "pinyin": ["wushi", "liemoren"],
    },
    "A Plague Tale: Innocence": {"zh": "瘟疫传说：无罪", "aliases": ["瘟疫传说无罪"]},
    "A Plague Tale: Requiem": {"zh": "瘟疫传说：安魂曲", "aliases": ["瘟疫传说安魂曲"]},
    "Ace Combat 7: Skies Unknown": {"zh": "皇牌空战 7：未知空域", "aliases": ["皇牌空战7"]},
    "AI Limit": {"zh": "无限机兵", "aliases": ["AI Limit无限机兵"]},
    "Ancestors: The Humankind Odyssey": {"zh": "先祖：人类奥德赛"},
    "Anno 1404 – History Edition": {"zh": "纪元 1404：历史版", "aliases": ["纪元1404"]},
    "Another Crab’s Treasure": {"zh": "蟹蟹寻宝奇遇", "aliases": ["螃蟹寻宝"]},
    "Arrow A Row": {"zh": "箭箭剑", "aliases": ["箭箭剑"]},
    "Assassin's Creed Unity": {"zh": "刺客信条：大革命", "aliases": ["刺客信条大革命"]},
    "Assassin’s Creed IV: Black Flag": {"zh": "刺客信条 IV：黑旗", "aliases": ["刺客信条黑旗"]},
    "Assassin’s Creed Mirage": {"zh": "刺客信条：幻景"},
    "Assassin’s Creed Odyssey": {"zh": "刺客信条：奥德赛"},
    "Assassin’s Creed Origins": {"zh": "刺客信条：起源"},
    "Assassin’s Creed Shadows": {"zh": "刺客信条：影"},
    "Assassin’s Creed Valhalla": {"zh": "刺客信条：英灵殿"},
    "Astroneer": {"zh": "异星探险家"},
    "Azur Lane: Crosswave": {"zh": "碧蓝航线 Crosswave", "aliases": ["碧蓝航线"]},
    "Baldur’s Gate 3": {"zh": "博德之门 3", "aliases": ["博德之门3", "BG3"]},
    "Call Of Duty: Modern Warfare 2 Remastered": {"zh": "使命召唤：现代战争 2 重制版", "aliases": ["现代战争2重制版"]},
    "Commandos 2 – HD Remaster": {"zh": "盟军敢死队 2：高清复刻版", "aliases": ["盟军敢死队2"]},
    "Contra: Rogue Corps": {"zh": "魂斗罗：流氓军团"},
    "Dark Souls Prepare To Die Edition": {
        "zh": "黑暗之魂：受死版",
        "aliases": ["黑暗之魂1", "黑暗之魂一", "黑魂1", "黑魂受死版"],
    },
    "Dark Souls: Remastered": {
        "zh": "黑暗之魂：重制版",
        "aliases": ["黑暗之魂1", "黑暗之魂一", "黑魂1", "黑魂重制版"],
    },
    "Dead Space 2": {"zh": "死亡空间 2", "aliases": ["死亡空间2"]},
    "Death Road to Canada": {"zh": "加拿大死亡之路"},
    "Death Stranding Director’s Cut": {"zh": "死亡搁浅：导演剪辑版", "aliases": ["死亡搁浅"]},
    "Death’s Door": {"zh": "死亡门扉"},
    "Death’s Gambit: Afterlife": {"zh": "死亡赌局：来世"},
    "Devil May Cry 4: Special Edition": {"zh": "鬼泣 4：特别版", "aliases": ["鬼泣4"]},
    "Devil Slayer – Raksasi": {"zh": "斩妖 Raksasi", "aliases": ["斩妖"]},
    "Devil’s Hunt": {"zh": "恶魔狩猎"},
    "DOOM Eternal": {"zh": "毁灭战士：永恒", "aliases": ["毁灭战士永恒"]},
    "Door Kickers: Action Squad": {"zh": "破门而入：行动小队"},
    "Doraemon Story Of Seasons": {"zh": "哆啦A梦 牧场物语"},
    "Dragon Ball FighterZ": {"zh": "龙珠斗士 Z", "aliases": ["龙珠斗士Z"]},
    "Dragon Ball Xenoverse 2": {"zh": "龙珠：超宇宙 2", "aliases": ["龙珠超宇宙2"]},
    "Dragon Ball Z: Kakarot": {"zh": "龙珠 Z：卡卡罗特", "aliases": ["龙珠卡卡罗特"]},
    "Dragon Ball: Sparking! ZERO": {"zh": "七龙珠 电光炸裂！ZERO", "aliases": ["龙珠电光炸裂ZERO"]},
    "Dragon Quest VII Reimagined": {"zh": "勇者斗恶龙 VII 重制版", "aliases": ["勇者斗恶龙7"]},
    "DRAGON QUEST XI S: Echoes of an Elusive Age Definitive Edition": {"zh": "勇者斗恶龙 XI S：寻觅逝去的时光 决定版", "aliases": ["勇者斗恶龙11S", "DQ11S"]},
    "Dragon’s Dogma 2": {"zh": "龙之信条 2", "aliases": ["龙信2"]},
    "Dragon’s Dogma: Dark Arisen": {"zh": "龙之信条：黑暗觉者"},
    "Dungeon of the Endless": {"zh": "无尽地牢"},
    "Dying Light: Enhanced Edition": {"zh": "消逝的光芒：增强版", "aliases": ["消光"]},
    "Dynasty Warriors: Origins": {"zh": "真三国无双：起源", "aliases": ["真三起源"]},
    "Endzone – A World Apart": {"zh": "末日地带：与世隔绝"},
    "Europa Universalis IV": {"zh": "欧陆风云 IV", "aliases": ["欧陆风云4"]},
    "Everspace": {"zh": "永恒空间"},
    "Fairy Tail": {"zh": "妖精的尾巴"},
    "FINAL FANTASY TACTICS - The Ivalice Chronicles": {"zh": "最终幻想战略版：伊瓦利斯编年史", "aliases": ["最终幻想战略版"]},
    "Final Fantasy VII Rebirth": {"zh": "最终幻想 VII 重生", "aliases": ["最终幻想7重生", "FF7重生"]},
    "God Eater 3": {"zh": "噬神者 3", "aliases": ["噬神者3"]},
    "God Forsaken": {"zh": "神弃之地"},
    "Half-Life: Alyx": {"zh": "半衰期：爱莉克斯", "aliases": ["半条命爱莉克斯"]},
    "Hero’s Adventure": {"zh": "大侠立志传"},
    "HITMAN 2": {"zh": "杀手 2", "aliases": ["杀手2"]},
    "Inazuma Eleven: Victory Road": {"zh": "闪电十一人：英雄们的胜利之路", "aliases": ["闪电十一人胜利之路"]},
    "Iratus: Lord of the Dead": {"zh": "伊拉特斯：死之主"},
    "Jianghu Chronicles": {"zh": "江湖录"},
    "JoJo’s Bizarre Adventure: All-Star Battle R": {"zh": "JOJO的奇妙冒险 群星之战 重制版", "aliases": ["JOJO群星之战R"]},
    "JUMP FORCE": {"zh": "Jump 大乱斗", "aliases": ["Jump Force"]},
    "Jurassic World Evolution": {"zh": "侏罗纪世界：进化"},
    "Kingdom Hearts 0.2: Birth by Sleep – A Fragmentary Passage": {"zh": "王国之心 0.2 梦中降生：片段旅程", "aliases": ["王国之心0.2"]},
    "Kingdom Rush Vengeance – Tower Defense": {"zh": "王国保卫战：复仇", "aliases": ["王国保卫战复仇"]},
    "King’s Bounty II": {"zh": "国王的恩赐 II", "aliases": ["国王的恩赐2"]},
    "Library Of Ruina": {"zh": "废墟图书馆"},
    "Marvel’s Avengers": {"zh": "漫威复仇者联盟"},
    "Marvel’s Guardians of the Galaxy": {"zh": "漫威银河护卫队"},
    "Marvel’s Midnight Suns": {"zh": "漫威暗夜之子"},
    "Marvel’s Spider-Man 2": {"zh": "漫威蜘蛛侠 2", "aliases": ["蜘蛛侠2"]},
    "Marvel’s Spider-Man Remastered": {"zh": "漫威蜘蛛侠：重制版", "aliases": ["蜘蛛侠重制版"]},
    "Marvel’s Spider-Man: Miles Morales": {"zh": "漫威蜘蛛侠：迈尔斯·莫拉莱斯", "aliases": ["蜘蛛侠迈尔斯"]},
    "Mobile Suit Gundam Seed Battle Destiny Remastered": {"zh": "机动战士高达SEED 战斗命运 重制版", "aliases": ["高达SEED战斗命运"]},
    "Monkey King: Hero is Back": {"zh": "西游记之大圣归来", "aliases": ["大圣归来"]},
    "My Hero One’s Justice 2": {"zh": "我的英雄学院 唯我正义 2", "aliases": ["我的英雄学院2"]},
    "Narcos: Rise of the Cartels": {"zh": "毒枭：卡特尔崛起"},
    "Need for Speed: Most Wanted": {"zh": "极品飞车：最高通缉", "aliases": ["极品飞车最高通缉"]},
    "Ni no Kuni: Wrath of the White Witch Remastered": {"zh": "二之国：白色圣灰的女王 重制版", "aliases": ["二之国白色圣灰女王"]},
    "NieR: Automata": {"zh": "尼尔：机械纪元", "aliases": ["尼尔机械纪元"]},
    "Ninja Gaiden 2 Black": {"zh": "忍者龙剑传 2 黑之章", "aliases": ["忍龙2黑之章"]},
    "Nioh 2 The Complete Edition": {"zh": "仁王 2 完全版", "aliases": ["仁王2"]},
    "Nioh: Complete Edition": {"zh": "仁王 完全版"},
    "No Man’s Sky": {"zh": "无人深空"},
    "Nobody – The Turnaround": {"zh": "大多数"},
    "Octopath Traveler 0": {"zh": "八方旅人 0", "aliases": ["歧路旅人0"]},
    "One Piece: Pirate Warriors 4": {"zh": "海贼无双 4", "aliases": ["航海王海贼无双4"]},
    "One Punch Man: A Hero Nobody Knows": {"zh": "一拳超人：无名英雄"},
    "PvZ2 Gardendless": {"zh": "植物大战僵尸 2：Gardendless", "aliases": ["植物大战僵尸2", "PVZ2"]},
    "Resident Evil 3": {"zh": "生化危机 3", "aliases": ["生化3"]},
    "Resist the succubus-The end of the female Knight": {"zh": "抵抗魅魔：女骑士的终末", "aliases": ["抵抗魅魔", "女骑士的终末"]},
    "Robin Hood – Sherwood Builders": {"zh": "罗宾汉：舍伍德建造者"},
    "Romance of the Three Kingdoms 8 Remake": {"zh": "三国志 8 重制版", "aliases": ["三国志8重制版"]},
    "Romance of the Three Kingdoms XIV": {"zh": "三国志 14", "aliases": ["三国志14"]},
    "Sand Land": {"zh": "沙漠大冒险"},
    "Sid Meier’s Civilization VII": {"zh": "席德·梅尔的文明 VII", "aliases": ["文明7"]},
    "Silent Hill f": {"zh": "寂静岭 f"},
    "Songs of Silence": {"zh": "寂静之歌"},
    "Soulcalibur VI": {"zh": "灵魂能力 VI", "aliases": ["灵魂能力6"]},
    "SpellForce 3: Soul Harvest": {"zh": "咒语力量 3：灵魂收割", "aliases": ["咒语力量3"]},
    "SpongeBob SquarePants: Battle for Bikini Bottom – Rehydrated": {"zh": "海绵宝宝：比奇堡的冒险 重新灌水", "aliases": ["海绵宝宝比奇堡"]},
    "Stoneshard": {"zh": "石质碎片"},
    "Story of Seasons: Grand Bazaar": {"zh": "牧场物语：来吧！风之繁华集市", "aliases": ["牧场物语风之集市"]},
    "Street Fighter V: Champion Edition": {"zh": "街头霸王 V：冠军版", "aliases": ["街霸5"]},
    "Subverse": {"zh": "Subverse"},
    "Sultan’s Game": {"zh": "苏丹的游戏"},
    "Super Monkey Ball: Banana Blitz HD": {"zh": "超级猴子球：香蕉闪电战 HD", "aliases": ["超级猴子球"]},
    "Terminator: Dark Fate – Defiance": {"zh": "终结者：黑暗命运 反抗"},
    "Terminator: Resistance": {"zh": "终结者：反抗军"},
    "The King is Watching": {"zh": "国王在看"},
    "The King of Fighters XV": {"zh": "拳皇 XV", "aliases": ["拳皇15", "KOF15"]},
    "The Legend of Heroes: Trails of Cold Steel III": {"zh": "英雄传说：闪之轨迹 III", "aliases": ["闪之轨迹3"]},
    "The Outer Worlds: Spacer’s Choice Edition": {"zh": "天外世界：太空人之选版", "aliases": ["天外世界"]},
    "Tokyo Ghoul: re Call to Exist": {"zh": "东京喰种：re CALL to EXIST", "aliases": ["东京喰种"]},
    "Total War: Warhammer II": {"zh": "全面战争：战锤 II", "aliases": ["全战战锤2"]},
    "Touhou Mystia’s Izakaya": {"zh": "东方夜雀食堂"},
    "Trials of Mana": {"zh": "圣剑传说 3：重制版", "aliases": ["圣剑传说3"]},
    "Trine 4: The Nightmare Prince": {"zh": "三位一体 4：梦魇王子", "aliases": ["三位一体4"]},
    "Vampire’s Fall: Origins": {"zh": "吸血鬼之殇：起源"},
    "Warhammer 40,000: Chaos Gate – Daemonhunters": {"zh": "战锤 40K：混沌之门 恶魔猎人", "aliases": ["战锤40K混沌之门"]},
    "Warhammer 40,000: Dawn of War – Definitive Edition": {"zh": "战锤 40K：战争黎明 决定版", "aliases": ["战争黎明决定版"]},
    "Warhammer: Chaosbane": {"zh": "战锤：混沌祸根"},
    "Warriors: Abyss": {"zh": "无双 深渊"},
    "Werewolf: The Apocalypse – Earthblood": {"zh": "狼人之末日怒吼：地血"},
    "World War Z/World War Z: Aftermath": {"zh": "僵尸世界大战/僵尸世界大战：劫后余生", "aliases": ["僵尸世界大战"]},
    "Wuchang: Fallen Feathers": {"zh": "明末：渊虚之羽", "aliases": ["明末渊虚之羽"]},
    "Yakuza 0": {
        "zh": "如龙0",
        "aliases": ["人中之龙0", "人中之龍0", "龍が如く0", "龙が如く0"],
        "pinyin": ["renzhongzhilong0", "rulong0", "ryugagotoku0"],
    },
    "Yakuza 0 Director’s Cut": {
        "zh": "如龙 0 导演剪辑版",
        "aliases": [
            "如龙0",
            "人中之龙０ 誓约的场所 导演剪辑版",
            "人中之龍０ 誓約的場所 導演剪輯版",
        ],
    },
    "Yakuza 3 Remastered": {
        "aliases": ["人中之龙３", "人中之龍３", "如龙3"],
        "pinyin": ["renzhongzhilong3", "rulong3"],
    },
    "Yakuza 4 Remastered": {
        "aliases": ["人中之龙４ 继承传说者", "人中之龍４ 繼承傳說者", "如龙4"],
    },
    "Yakuza 5 Remastered": {
        "aliases": ["人中之龙５ 实现梦想者", "人中之龍５ 實現夢想者", "如龙5"],
    },
    "Yakuza 6: The Song of Life": {
        "aliases": ["人中之龙６ 生命诗篇。", "人中之龍６ 生命詩篇。", "如龙6"],
    },
    "Yakuza Kiwami": {
        "aliases": ["人中之龙 极", "人中之龍 極", "龍が如く 極"],
        "pinyin": ["renzhongzhilongji", "rulongji", "ryugagotokukiwami"],
    },
    "Yakuza Kiwami 2": {
        "aliases": ["人中之龙 极２", "人中之龍 極２", "龍が如く 極２"],
        "pinyin": ["renzhongzhilongji2", "rulongji2", "ryugagotokukiwami2"],
    },
    "Yakuza Kiwami 3 & Dark Ties": {
        "aliases": [
            "人中之龙 极３ / 人中之龙３外传 Dark Ties",
            "人中之龍 極３ / 人中之龍３外傳 Dark Ties",
            "龍が如く 極３ / 龍が如く３外伝 Dark Ties",
        ],
        "pinyin": ["renzhongzhilongji3", "rulongji3", "ryugagotokukiwami3"],
    },
    "Yakuza: Like a Dragon": {
        "aliases": [
            "人中之龙7 光与暗的去向 国际版",
            "人中之龍7 光與闇的去向 國際版",
            "如龙7",
        ],
    },
    "Like a Dragon: Ishin!": {
        "aliases": ["人中之龙 维新！极", "人中之龍 維新！ 極", "如龙维新极"],
    },
    "Like a Dragon Gaiden: The Man Who Erased His Name": {
        "aliases": ["人中之龙7外传 无名之龙", "人中之龍7外傳 英雄無名", "如龙7外传"],
    },
    "Like a Dragon: Infinite Wealth": {
        "aliases": ["人中之龙８", "人中之龍８", "如龙8"],
    },
    "Like a Dragon: Pirate Yakuza in Hawaii": {
        "aliases": [
            "人中之龙８外传 Pirates in Hawaii",
            "人中之龍８外傳 Pirates in Hawaii",
            "如龙8外传",
        ],
    },
    "Ys VIII: Lacrimosa of Dana": {"zh": "伊苏 VIII：达娜的安魂曲", "aliases": ["伊苏8"]},
    "Ys: Memories of Celceta": {"zh": "伊苏：塞尔塞塔的树海"},
}

IGNORED_TITLES = {
    "My Trainers Archive (From 2012-2019.05)",
    "Trainers",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def clean_title(value: str) -> str:
    title = value.strip()
    title = re.sub(r"\s+Trainer$", "", title, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", title)


def is_ignored_title(value: str) -> bool:
    return clean_title(value) in IGNORED_TITLES


def sort_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def has_chinese(value: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", value))


def titles_from_gcm_trainers(path: Path) -> set[str]:
    titles: set[str] = set()
    for item in load_json(path):
        game_name = clean_title(str(item.get("game_name", "")))
        if game_name and game_name.lower() != "none" and not is_ignored_title(game_name):
            titles.add(game_name)
    return titles


def translations_from_gcm(path: Path) -> dict[str, str]:
    translations: dict[str, str] = {}
    for item in load_json(path):
        en = clean_title(str(item.get("en_US", "")))
        zh = str(item.get("zh_CN", "")).strip()
        if en and zh:
            translations[en] = zh
    return translations


def titles_from_fling_html(html_text: str) -> set[str]:
    titles: set[str] = set()
    pattern = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.IGNORECASE | re.DOTALL)
    for match in pattern.finditer(html_text):
        attrs = match.group(1)
        if "/trainer/" not in attrs.lower():
            continue
        text = html.unescape(re.sub(r"<[^>]+>", "", match.group(2))).strip()
        title = clean_title(text)
        if title and not is_ignored_title(title):
            titles.add(title)
    return titles


def fetch_text(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "user-agent": "Game-Cheats-Deck-Title-Builder/1.0",
            "accept": "text/html,application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def steam_appid_for_title(title: str) -> int | None:
    query = urllib.parse.urlencode({"term": title, "l": "english", "cc": "us"})
    data = json.loads(fetch_text(f"https://store.steampowered.com/api/storesearch/?{query}"))
    items = data.get("items") or []
    wanted = sort_key(title)
    best_score = 0.0
    best_appid: int | None = None
    for item in items[:5]:
        candidate = str(item.get("name", ""))
        score = SequenceMatcher(None, wanted, sort_key(candidate)).ratio()
        if score > best_score:
            best_score = score
            best_appid = item.get("id")
    return best_appid if best_score >= 0.78 else None


def steam_zh_for_title(title: str) -> str | None:
    appid = steam_appid_for_title(title)
    if not appid:
        return None
    query = urllib.parse.urlencode({"appids": appid, "l": "schinese", "cc": "cn"})
    data = json.loads(fetch_text(f"https://store.steampowered.com/api/appdetails?{query}"))
    name = str(data.get(str(appid), {}).get("data", {}).get("name", "")).strip()
    return name if name and has_chinese(name) else None


def build_title_translations(
    gcm_trainers_paths: list[Path],
    upstream_translation_paths: list[Path],
    extra_titles: list[str],
    fetch_steam: bool = False,
    steam_delay: float = 0.25,
) -> dict[str, list[dict[str, Any]]]:
    titles = {clean_title(title) for title in extra_titles if clean_title(title) and not is_ignored_title(title)}
    for path in gcm_trainers_paths:
        titles.update(titles_from_gcm_trainers(path))

    imported: dict[str, str] = {}
    for path in upstream_translation_paths:
        imported.update(translations_from_gcm(path))

    entries: list[dict[str, Any]] = []
    for title in sorted(titles, key=lambda item: item.lower()):
        manual = MANUAL_TRANSLATIONS.get(title, {})
        zh = str(manual.get("zh") or imported.get(title) or "")
        source_parts: list[str] = []
        if title in imported:
            source_parts.append("gcm_translations")
        if manual:
            source_parts.append("manual")
        if not zh and fetch_steam:
            try:
                zh = steam_zh_for_title(title) or ""
            except Exception:
                zh = ""
            time.sleep(steam_delay)
            if zh:
                source_parts.append("steam_store")

        entry = {
            "en": title,
            "zh": zh,
            "aliases": manual.get("aliases", []),
            "pinyin": manual.get("pinyin", []),
            "source": "+".join(source_parts) if source_parts else "generated",
            "status": "verified" if zh and "steam_store" not in source_parts else ("generated" if zh else "needs_review"),
        }
        entries.append(entry)

    return {"entries": entries}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build GC Deck title translation search data.")
    parser.add_argument("--gcm-trainers", action="append", default=[], type=Path)
    parser.add_argument("--upstream-translations", action="append", default=[], type=Path)
    parser.add_argument("--extra-title", action="append", default=[])
    parser.add_argument("--fling-listing-url")
    parser.add_argument("--fetch-steam", action="store_true")
    parser.add_argument("--steam-delay", type=float, default=0.25)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    extra_titles = list(args.extra_title)
    if args.fling_listing_url:
        extra_titles.extend(titles_from_fling_html(fetch_text(args.fling_listing_url)))

    data = build_title_translations(
        gcm_trainers_paths=args.gcm_trainers,
        upstream_translation_paths=args.upstream_translations,
        extra_titles=extra_titles,
        fetch_steam=args.fetch_steam,
        steam_delay=args.steam_delay,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(data['entries'])} title translations to {args.output}")


if __name__ == "__main__":
    main()

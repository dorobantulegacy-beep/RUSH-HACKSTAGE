"""Seed RUSH: 3 festivaluri demo + canalele private + camerele inter-festivaluri.

Rulare, din folderul backend/:
    python -m db.seed
"""
from api.common import dump_json, slugify
from db.connection import db_session, init_db

PRIVATE_CHANNELS = (
    ("general", "Discuții generale ale echipei festivalului"),
    ("foto-video", "Coordonare fotografi, videografi și voluntari"),
    ("aprobare-live", "Aprobarea pachetelor în timp real"),
)

INTER_CHANNELS = (
    ("#toate-festivalurile", "Discuții între festivaluri"),
    ("#provocări-for-you", "Provocări și idei pentru feed-ul For You"),
    ("#echipamente-c2c", "Echipamente foto-video second-hand / de împrumut"),
)

FESTIVALS = (
    {
        "festival_id": "beach-please",
        "name": "BEACH, PLEASE!",
        "edition": "2026",
        "location": "Costinești",
        "primary_color": "#00E5FF",
        "font_family": "Space Grotesk",
        "visual_preset": "Stage Contrast",
        "tone_of_voice": "Energie de plajă, direct, umor scurt",
        "mandatory_hashtags": ["#BeachPlease", "#Costinesti", "#Mainstage"],
        "watermark_position": "bottom-right",
    },
    {
        "festival_id": "untold",
        "name": "UNTOLD",
        "edition": "2026",
        "location": "Cluj-Napoca",
        "primary_color": "#FF3CAC",
        "font_family": "Montserrat",
        "visual_preset": "35mm Analog",
        "tone_of_voice": "Cinematic, premium, luminos",
        "mandatory_hashtags": ["#UNTOLD", "#ClujNapoca", "#Mainstage"],
        "watermark_position": "bottom-left",
    },
    {
        "festival_id": "robotika",
        "name": "ROBOTIKA FEST",
        "edition": "2026",
        "location": "Târgu Mureș",
        "primary_color": "#B6FF00",
        "font_family": "Space Grotesk",
        "visual_preset": "Noir Backstage",
        "tone_of_voice": "Tech, futurist, energic",
        "mandatory_hashtags": ["#RobotikaFest", "#TarguMures", "#Backstage"],
        "watermark_position": "top-right",
    },
)


def seed() -> None:
    init_db()
    with db_session() as conn:
        for festival in FESTIVALS:
            conn.execute(
                """
                INSERT OR IGNORE INTO festivals
                    (festival_id, name, edition, location, primary_color, font_family,
                     visual_preset, tone_of_voice, mandatory_hashtags_json, watermark_position)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    festival["festival_id"],
                    festival["name"],
                    festival["edition"],
                    festival["location"],
                    festival["primary_color"],
                    festival["font_family"],
                    festival["visual_preset"],
                    festival["tone_of_voice"],
                    dump_json(festival["mandatory_hashtags"]),
                    festival["watermark_position"],
                ),
            )
            for name, topic in PRIVATE_CHANNELS:
                channel_id = f"ch_{festival['festival_id']}_{slugify(name)}"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO chat_channels (channel_id, scope, festival_id, name, topic)
                    VALUES (?, 'festival', ?, ?, ?)
                    """,
                    (channel_id, festival["festival_id"], f"#{name}", topic),
                )

        for name, topic in INTER_CHANNELS:
            channel_id = f"ch_inter_{slugify(name)}"
            conn.execute(
                """
                INSERT OR IGNORE INTO chat_channels (channel_id, scope, festival_id, name, topic)
                VALUES (?, 'inter', NULL, ?, ?)
                """,
                (channel_id, name, topic),
            )

    with db_session() as conn:
        festivals = conn.execute("SELECT COUNT(*) FROM festivals").fetchone()[0]
        channels = conn.execute("SELECT COUNT(*) FROM chat_channels").fetchone()[0]
    print(f"Seed complet: {festivals} festivaluri, {channels} canale de chat.")


if __name__ == "__main__":
    seed()

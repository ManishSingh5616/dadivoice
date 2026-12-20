# -*- coding: utf-8 -*-
"""A made-up dadi-style gajar halwa transcript in Amazon Transcribe's JSON shape."""
SAMPLE_LINES = [
    "सबसे पहले गाजर को कद्दूकस कर लो",
    "अब कढ़ाई में घी डालो थोड़ा सा घी इतना",
    "फिर गाजर डालो और भूनो जब तक गाजर का रंग बदल न जाए",
    "लगभग दस मिनट भूनना है",
    "अरे बेटा ध्यान रखना",
    "अब दूध डालो करीब आधा लीटर",
    "धीमी आँच पर पकाओ थोड़ी देर जब तक दूध सूख न जाए",
    "चीनी डालो अंदाज़ से जितनी मीठा चाहिए",
    "फिर एक चुटकी इलायची पाउडर",
    "ऊपर से काजू बादाम डालो एक मुट्ठी",
    "दो चम्मच घी भी डाल देना",
]


def make_transcribe(lines=SAMPLE_LINES, low_conf=("इलायची",), language="hi-IN"):
    items, t = [], 1.0
    for line in lines:
        for w in line.split():
            items.append({"type": "pronunciation", "start_time": f"{t:.2f}", "end_time": f"{t + 0.4:.2f}",
                          "alternatives": [{"confidence": "0.5" if w in low_conf else "0.97", "content": w}]})
            t += 0.45
        t += 1.6
    return {"results": {"language_code": language, "transcripts": [{"transcript": " ".join(lines)}], "items": items}}

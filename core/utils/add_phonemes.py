import math

try:
    import nltk
    from g2p_en import G2p

    try:
        nltk.data.find("taggers/averaged_perceptron_tagger_eng")
    except LookupError:
        nltk.download("averaged_perceptron_tagger_eng", quiet=True)

    _G2P = G2p()
except Exception:
    _G2P = None


def _word_to_phonemes(word: str):
    """Return phoneme list safely even for Malayalam or non-English narration words."""
    if not word:
        return ["AA"]
    if word.isascii() and _G2P is not None:
        try:
            phones = [p for p in _G2P(word) if isinstance(p, str) and p.strip()]
            if phones:
                return phones
        except Exception:
            pass
    # Fallback for Malayalam/Unicode/numbers in narration mode
    return ["AA", "AH"] if len(word) > 2 else ["AA"]


def distribute_frames(data):
    phonemes = data.get("phonemes") or ["AA"]
    init_frame = int(data["init_frame"])
    final_frame = int(data["final_frame"])
    total_frames = max(1, final_frame - init_frame)

    phoneme_count = max(1, len(phonemes))
    frames_per_phoneme = total_frames // phoneme_count
    leftover_frames = total_frames % phoneme_count

    phonemes_frame = []
    for phoneme in phonemes:
        frames = frames_per_phoneme
        if leftover_frames > 0:
            frames += 1
            leftover_frames -= 1
        phonemes_frame.append({"name": phoneme, "frames": max(1, frames)})

    return phonemes_frame


def add_phonemes(data, FRAME_PER_SECOUND=24, EXTRA_TIME=0):
    words = data.get("words") or []
    last_end = float(words[-1].get("end", 3.0)) if words else 3.0
    audio_end_time = math.ceil(last_end + float(EXTRA_TIME))

    print("FRAME_PER_SECOUND:", FRAME_PER_SECOUND)
    print("AUDO_END_TIME  : ", audio_end_time)

    for each_data in words:
        word_str = str(each_data.get("word", ""))
        each_data["phonemes"] = _word_to_phonemes(word_str)
        start_t = float(each_data.get("start", 0.0))
        end_t = max(start_t + 0.08, float(each_data.get("end", start_t + 0.2)))

        each_data["init_frame"] = math.floor(start_t * FRAME_PER_SECOUND)
        each_data["final_frame"] = max(
            each_data["init_frame"] + 1,
            math.ceil(end_t * FRAME_PER_SECOUND),
        )
        each_data["diff"] = each_data["final_frame"] - each_data["init_frame"]
        each_data["phonemes_frame"] = distribute_frames(each_data)

    data["FRAME_PER_SECOUND"] = FRAME_PER_SECOUND
    data["AUDO_END_TIME"] = audio_end_time
    data["TOTAL_VIDEO_FRAMES"] = audio_end_time * FRAME_PER_SECOUND + 1
    data["MODE"] = "narration"

    return data

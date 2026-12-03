"""Cheap perceptual comparison on already decoded portrait frames.
Not a semantic classifier or a prediction of audience retention.
"""
def visual_signature(frames):
    # Color thumbnails preserve composition even when the file is re-encoded.
    # No extra decode, model, provider request or persistent image file.
    from PIL import Image
    return [frame.convert("RGB").resize((12,20),Image.Resampling.BILINEAR).tobytes().hex()
            for frame in frames[:3]]

def compare_signatures(current,previous):
    if not current:
        return {"state":"unavailable"}
    def distance(a,b):
        try:
            a,b=bytes.fromhex(a),bytes.fromhex(b)
            if len(a)!=720 or len(b)!=720:
                return 1.
            return sum(abs(x-y) for x,y in zip(a,b))/(255*720)
        except (ValueError,TypeError):
            return 1.
    # Multiple actual frames must match a prior composition. A single
    # shared background or similar animal color is not sufficient.
    best=min((sum(min(distance(a,b) for b in prior) for a in current)/len(current)
              for prior in previous if prior),default=1.)
    return {"state":"similar" if len(current)>=2 and best<=.075 else "distinct",
            "nearest_mean_rgb_distance":round(best,4),"scope":"sampled_actual_crop_composition"}

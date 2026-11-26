"""رموز التصميم (ألوان/أحجام) مأخوذة من ملفات design/*.dc.html. تغيير المظهر يتم من هنا فقط."""
LIGHT = dict(bg="#F4F6F7", card="#FFFFFF", line="#E1E8EA", border="#D3DCDF", text="#17262B", muted="#52646A",
             primary="#0B6B63", on_primary="#FFFFFF", side="#0B3B38", side2="#124A46", side_text="#E6F1F0",
             side_muted="#A9C9C6", accent="#F2B544", danger="#B42318", danger_bg="#FDECEA", ok="#0B6B63",
             ok_bg="#E3F3F1", warn="#8A5A00", warn_bg="#FFF3D6", info="#1D4E89", info_bg="#E6EEF8",
             chip="#EDF2F3")
DARK = dict(bg="#0F1A1C", card="#162427", line="#223437", border="#2C4246", text="#E6F1F0", muted="#9DB5B8",
            primary="#2FB3A6", on_primary="#06201D", side="#0A2624", side2="#103634", side_text="#E6F1F0",
            side_muted="#7FA6A2", accent="#F2B544", danger="#F0857B", danger_bg="#3A1D1A", ok="#5CD0C3",
            ok_bg="#13332F", warn="#F2B544", warn_bg="#3A2E10", info="#8DB8F0", info_bg="#16283D",
            chip="#1B2F32")
FONT = "Cairo"              # خط التطبيق المضمّن ضمن assets/fonts
_cur = dict(LIGHT)


def set_mode(mode: str, brand: str | None = None):
    _cur.clear()
    _cur.update(DARK if mode == "dark" else LIGHT)
    if brand and mode != "dark":
        _cur["primary"] = brand


def c(name: str) -> str:
    return _cur[name]

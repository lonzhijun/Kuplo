# dmgbuild 设置：由 Agentcore/scripts/build-desktop.py --dmg 调用。
# 手动重建示例：
#   pip install dmgbuild
#   dmgbuild -s Agentcore/scripts/dmg/settings.py \
#     -D app=Agentcore/dist/Kuplo.app \
#     -D background=Agentcore/scripts/dmg/background.png \
#     -D volume_icon=Agentcore/dist/Kuplo.app/Contents/Resources/AppIcon.icns \
#     Kuplo Agentcore/dist/Kuplo-0.1.0-macOS-arm64.dmg

import os.path

app = defines.get("app")
background = defines.get("background")
volume_icon = defines.get("volume_icon")

volume_name = "Kuplo"
format = "UDZO"
files = [app]
symlinks = {"Applications": "/Applications"}

icon_locations = {
    "Kuplo.app": (170, 190),
    "Applications": (490, 190),
}

background = background
window_rect = ((200, 140), (660, 524))
default_view = "icon-view"
icon_size = 112
text_size = 13

show_status_bar = False
show_tab_view = False
show_toolbar = False
show_pathbar = False
show_sidebar = False
arrange_by = None

if volume_icon and os.path.exists(volume_icon):
    icon = volume_icon

"""Embed the USB switch as a Windows icon group after go build."""
import struct
import sys
from io import BytesIO

import pywin32_bootstrap
import win32api
import wx


from artwork import ICON_SIZES, switch_bitmap


def icon_png(size):
    image = switch_bitmap(size).ConvertToImage()
    stream = BytesIO()
    if not image.SaveFile(stream, wx.BITMAP_TYPE_PNG):
        raise RuntimeError("Could not encode icon")
    return stream.getvalue()


def embed(path):
    sizes = ICON_SIZES
    group = struct.pack("<HHH", 0, 1, len(sizes))
    handle = win32api.BeginUpdateResource(path, False)
    try:
        for index, size in enumerate(sizes, 1):
            data = icon_png(size)
            win32api.UpdateResource(handle, 3, index, data, 0)  # RT_ICON
            side = size % 256
            group += struct.pack("<BBBBHHIH", side, side, 0, 0, 1, 32, len(data), index)
        win32api.UpdateResource(handle, 14, 1, group, 0)  # RT_GROUP_ICON
    except BaseException:
        win32api.EndUpdateResource(handle, True)
        raise
    win32api.EndUpdateResource(handle, False)


if __name__ == "__main__":
    app = wx.App(False)
    embed(sys.argv[1])

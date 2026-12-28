"""Shared scalable USB switch artwork for wx and Windows resources."""
import wx
import wx.svg

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def switch_bitmap(size, active=False):
    color = "#087D68" if active else "#344966"
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
      <rect width="64" height="64" rx="14" fill="{color}"/>
      <rect x="20" y="6" width="24" height="14" rx="2" fill="#FFCB65"/>
      <path fill="{color}" d="M25 10h5v5h-5z M34 10h5v5h-5z"/>
      <path fill="#FFFFFF" d="M14 21h36v17a15 15 0 0 1-15 15v11h-6V53a15 15 0 0 1-15-15z"/>
      <path fill="none" stroke="{color}" stroke-width="4.5" stroke-linecap="round"
            d="M32 27v9 M25 31a10 10 0 1 0 14 0"/>
    </svg>"""
    image = wx.svg.SVGimage.CreateFromBytes(svg.encode("ascii"))
    return image.ConvertToBitmap(scale=size/64, width=size, height=size)

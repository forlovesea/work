from PIL import Image, ImageDraw

icon = Image.new('RGBA', (256, 256))
draw = ImageDraw.Draw(icon)
draw.rounded_rectangle((65, 2, 191, 253), 38, '#101b2c', '#8496aa', 6)
for y, color in zip((51, 128, 205), ('#ff4149', '#ffc32a', '#20eb94')):
    draw.ellipse((90, y-38, 166, y+38), '#050b12')
    draw.ellipse((96, y-32, 160, y+32), color)
    draw.ellipse((108, y-22, 122, y-8), '#fffbe3')
icon.save('signal.ico', sizes=[(n,n) for n in (16,24,32,48,64,128,256)])


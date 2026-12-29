import os; from PIL import Image
os.makedirs('frameshd',exist_ok=True)
for i in range(60): Image.open(f'frames/f_{i:03}.png').resize((1920,1080),Image.BICUBIC).save(f'frameshd/f_{i:03}.png',compress_level=1)

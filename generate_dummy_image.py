from PIL import Image

img = Image.new("RGB", (100, 100), color = "red")
img.save("/home/ubuntu/ozon-ai-tool/dummy_image.png")
print("Dummy image created: dummy_image.png")

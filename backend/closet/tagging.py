"""
Auto-tagging pipeline for uploaded clothing photos.

TODO (Andres):
- remove_background(image_file): use rembg to strip the background from an
  uploaded photo and return the processed image.
- classify_attributes(image): run a classifier or vision-language model to
  fill in category/color/pattern/brand. Model choice is still TBD per the
  proposal's Survey of Technology.
- tag_clothing_item(clothing_item): tie the two together and save the
  results onto the ClothingItem instance.
"""


def remove_background(image_file):
    raise NotImplementedError


def classify_attributes(image):
    raise NotImplementedError


def tag_clothing_item(clothing_item):
    raise NotImplementedError

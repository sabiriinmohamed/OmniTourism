"""Photos for the demo destinations and packages.

All images are freely licensed photos hosted on Wikimedia Commons; credits are
listed in docs/PHOTO-CREDITS.md. Used by seed_demo and by migration 0002 to fill
in `image_url` for rows that don't have one yet.
"""

COMMONS = "https://upload.wikimedia.org/wikipedia/commons/"

DESTINATION_PHOTOS = {
    "Mogadishu": COMMONS + "5/53/Liido_Beach_Muqdisho_2020.jpg",
    "Hargeisa & Laas Geel": COMMONS + "8/82/Laas_Geel_cow_and_human.jpg",
    "Berbera": COMMONS + "thumb/7/79/Berbera_city%2C_Somaliland.jpg/1280px-Berbera_city%2C_Somaliland.jpg",
    "Maasai Mara": COMMONS + "thumb/5/57/Maasai_Mara_National_Reserve_Kenya.jpg/1280px-Maasai_Mara_National_Reserve_Kenya.jpg",
    "Diani Beach": COMMONS + "thumb/3/39/Diani_Beach_02.jpg/1280px-Diani_Beach_02.jpg",
    "Amboseli": COMMONS + "f/fa/Elephants_at_Amboseli_national_park_against_Mount_Kilimanjaro.jpg",
    "Lamu Island": COMMONS + "thumb/4/49/Lamu%2C_Lamu_Island%2C_Kenya.jpg/1280px-Lamu%2C_Lamu_Island%2C_Kenya.jpg",
    "New York City": COMMONS + "thumb/1/13/Skyscrapers_of_Midtown_Manhattan_in_New_York_City.jpg/1280px-Skyscrapers_of_Midtown_Manhattan_in_New_York_City.jpg",
    "Grand Canyon": COMMONS + "thumb/8/8f/Grand_Canyon_Hopi_Point_Evening_Light_2013.jpg/1280px-Grand_Canyon_Hopi_Point_Evening_Light_2013.jpg",
    "Orlando": COMMONS + "thumb/f/f2/Lake_Eola_and_Orlando_Skyline_seen_in_2024.jpg/1280px-Lake_Eola_and_Orlando_Skyline_seen_in_2024.jpg",
}

# Packages that get their own photo; every other package uses its destination's.
PACKAGE_PHOTOS = {
    "MAR-MIG7": COMMONS + "thumb/0/00/Wildebeest-during-Great-Migration.JPG/1280px-Wildebeest-during-Great-Migration.JPG",
}


def photo_for_package(code, destination_name):
    return PACKAGE_PHOTOS.get(code) or DESTINATION_PHOTOS.get(destination_name, "")

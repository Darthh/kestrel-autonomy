# KestrelBeam flight assets

The seven MP3 loops are original Sound effects. The engine samples represent a quadcopter, helicopter, propeller plane and jet. Airflow, car tires and engine noise, and surf play separately. Each recording was trimmed, levelled and crossfaded at the loop point.

The lighting and material data come from [Poly Haven](https://polyhaven.com/license) under CC0.

- `sky.bin` contains the upper hemisphere of [Kloofendal 48d Partly Cloudy (Pure Sky)](https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky). The first seven levels are little-endian RGB9_E5 radiance from 2048 × 512 through 32 × 8. The direct sun is drawn separately, so radiance is capped at 32 before downsampling. The 16 × 4 level holds diffuse sky irradiance integrated with a cosine weight and divided by π.
- `ground.bin` holds three 512 × 512 RGBA8 layers in order, [Asphalt 02](https://polyhaven.com/a/asphalt_02), [Grass Path 2](https://polyhaven.com/a/grass_path_2) and [Coast Sand 01](https://polyhaven.com/a/coast_sand_01). Red and green store the OpenGL normal's X and Y. Blue stores diffuse luminance relative to the layer mean, with 128 as neutral. Alpha stores roughness. The shader blends the layers using colours in the aerial photograph.

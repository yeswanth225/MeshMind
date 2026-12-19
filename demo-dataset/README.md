# Network Lab image dataset

Ten small, valid PNG images are in `images/`. Their dimensions range from 9×7 to 18×16 pixels. `verification/generate-demo-images.py` deterministically regenerates them using Python standard library code. They contain only solid RGB pixels and no private data.

Copy the ten files to `demo-images/` at the root of each disposable registered worker Git workspace. Agents read only these fixed names and return file size and PNG dimensions. They do not send image contents. Use disposable workspaces for the presentation.

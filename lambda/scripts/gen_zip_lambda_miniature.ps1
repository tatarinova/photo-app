cd ..

Remove-Item -Recurse -Force .\temp_package -ErrorAction SilentlyContinue
Remove-Item -Force .\lambda_miniature.zip -ErrorAction SilentlyContinue

mkdir temp_package

python -m pip install --isolated Pillow==10.4.0 --platform manylinux2014_x86_64 --target .\temp_package --implementation cp --python-version 3.9 --only-binary=:all: --force-reinstall --no-user

Copy-Item gen_photo_miniatures.py -Destination .\temp_package\

Compress-Archive -Path .\temp_package\* -DestinationPath .\lambda_miniature.zip -Force

Remove-Item -Recurse -Force .\temp_package

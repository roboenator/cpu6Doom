# Disk and SD card image staging

The archive does not contain Centurion or Raspberry Pi disk images.
Only the directory structure and documentation are provided.

- centurion/: place authorized Centurion master images and separate
  disposable working copies here.
- raspberry-pi/: place Pi SD/boot image, sanitized release derivatives
  and configuration snapshots here.

All image contents are excluded from Git by default. Before distributing
an image, verify permissions to redistribute the OS, compiler/emulator and
any bundled software. Remove user accounts, credentials, tokens, SSH keys,
network settings, identifiable history and private data from release copies.
Do not alter the trusted master. Hash the original and each release:
```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath 'D:\cpu6Doom\disk-images\centurion\your-image.img'
```
Record image name, size, SHA256, device/geometry, OS/version, build date,
boot/run procedure, licensed contents, and whether master or working copy.
Use authorized large-file release storage when ready; never commit images
accidentally. A repository of source and reproducible setup instructions
is valuable even without distributing a full OS image.

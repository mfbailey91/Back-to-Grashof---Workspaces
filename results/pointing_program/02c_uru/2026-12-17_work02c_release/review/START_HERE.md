# URU 02C implementation kit

The review, commands and remaining limitations are in URU_02C_Review.md. The source folder contains the numerical package, Lab, tests and exporter needed for the replay. Use the separate Pointing_Lab_02C archive for the prebuilt boundary review. The mesh-data folder is generated in the last reproduction command.

The patch is relative to the local corrected 02B working tree, including its uncommitted changes. Verify the expected inputs against verification/patch-files.json. From that 02B checkout use git apply --check with the patch path before applying. The source folder already includes the changes. The two retained reference inputs have their own checksums.

The verification directory includes the final export audit. The arm10-edges test deliberately runs the interactive 8,192-box budget first and checks that the larger offline budget resolves each open point. The earlier checksums log records the original 02B release.

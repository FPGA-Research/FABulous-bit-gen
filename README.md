# FABulous bit_gen

Bitstream generation utilities for FABulous FPGA fabrics.

This package provides functionality for generating bitstreams from FASM (FPGA Assembly)
files for FABulous FPGA fabrics. It handles the conversion of place-and-route results
into configuration bitstreams that can be loaded onto the FPGA fabric.

## Features

- Parse FASM files containing FPGA configuration features
- Process configuration bits according to bitstream specifications
- Generate bitstream output in multiple formats:
  - Binary (.bin)
  - CSV (.csv)
  - Verilog header (.vh)
  - VHDL package (.vhd)

## Installation

```bash
pip install FABulous-bit-gen
```

## Usage

### Command Line

```bash
bit_gen genBitstream input.fasm spec.pkl output.bin
# Optional: sparse bitstream omitting frames untouched by any FASM feature
bit_gen genBitstream input.fasm spec.pkl output.bin --sparse
```

### Python API

```python
from pathlib import Path

from fabulous_bit_gen import gen_bitstream

gen_bitstream(Path("input.fasm"), Path("spec.pkl"), Path("output.bin"))
# Optional: emit a sparse binary (.bin) bitstream (preserves frames with functional 0-bits)
gen_bitstream(Path("input.fasm"), Path("spec.pkl"), Path("output.bin"), sparse=True)
```

## License

Apache Software License 2.0

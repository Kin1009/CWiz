WIZC ?= /Volumes/Code/Wiz/build/wizc
EMU_TOOLS := /Volumes/Code/Wiz/firmware-re/fx580/tools
STOCK_MODEL := /Volumes/Code/Wiz/emulator/models/fx-580VN X
BUILD := build
ROM := $(BUILD)/math-test.bin
MODEL := $(BUILD)/model
EVIDENCE := $(BUILD)/evidence

.PHONY: build run model pretest clean

build: $(ROM)

$(ROM): main.cwiz math_vars.cwiz math_math.cwiz math_tokens.cwiz math_parser.cwiz math_fmt.cwiz
	mkdir -p $(BUILD)
	$(WIZC) --cwapp -o $(ROM) main.cwiz

model: $(ROM)
	python3 tools/make_model.py --rom $(ROM) --stock "$(STOCK_MODEL)" --out $(MODEL)

run: model
	open -a CasioEmuMsvc --args --model $(MODEL)

pretest: build model
	python3 tools/drive_mathapp.py --rom $(ROM) --model $(MODEL) --out $(EVIDENCE)

clean:
	rm -rf $(BUILD)

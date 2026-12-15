// Bench proposal (D-401). Simulated angles in RAM, no motor or radio outputs.
#pragma once

#include <easycomm-buffered-tokenizer.h>
#include <easycomm-parser.h>
#include <easycomm-response-types-sprintf.h>

class SimulatedRotator {
 public:
  SimulatedRotator() { resetInput(); }

  // A reply remains valid until the next byte. The caller terminates the line.
  const char* receive(char byte) {
    if (discarding_) {
      if (byte == '\n' || byte == '\r') resetInput();
      return nullptr;
    }
    if (byte == '\0') {
      discarding_ = true;
      return nullptr;
    }
    const char* reply = nullptr;
    if (easycommBufferedTokenizerStrtok(&reader_, &byte, 1)) {
      if (reader_.has_token) {
        reply = handle(reader_.token);
        reader_.token_consumed = 1;
      }
      easycommBufferedTokenizerStrtok(&reader_, nullptr, 0);
    }
    if (reader_.buffer_overflow) discarding_ = true;
    return reply;
  }

 private:
  EasycommBufferedTokenizerState reader_{};
  char input_[32]{};
  char output_[16]{};
  bool discarding_ = false;
  EasycommResponseAzimuth azimuth_{};
  EasycommResponseElevation elevation_{};

  void resetInput() {
    discarding_ = false;
    easycommBufferedTokenizerState(&reader_);
    easycommBufferedTokenizerStateSetBuffers(&reader_, input_, sizeof(input_));
  }

  static bool parse(const char* word, EasycommData& command) {
    return easycommParseCommand(word, &command, EasycommParserStandard2);
  }

  // Hamlib model 202 sets both axes together and queries each separately.
  // Keep the old pair on any error, including a numeric prefix with junk.
  const char* handle(char* line) {
    char* second = strchr(line, ' ');
    if (second) *second++ = '\0';
    EasycommData first{};
    if (!parse(line, first)) return nullptr;
    if (!second) {
      if (first.commandId == EasycommIdGetAzimuth) {
        easycommResponseAzimuthSprintf(&azimuth_, output_);
        return output_;
      }
      if (first.commandId == EasycommIdGetElevation) {
        easycommResponseElevationSprintf(&elevation_, output_);
        return output_;
      }
      return nullptr;
    }

    EasycommData last{};
    if (!parse(second, last)) return nullptr;
    if (first.commandId == EasycommIdDoStopAzimuthMove &&
        last.commandId == EasycommIdDoStopElevationMove) {
      return nullptr;  // Simulated motion is instantaneous.
    }
    if (first.commandId != EasycommIdSetAzimuth ||
        last.commandId != EasycommIdSetElevation) return nullptr;

    EasycommResponseAzimuth az{first.as.setAzimuth.azimuth};
    EasycommResponseElevation el{last.as.setElevation.elevation};
    if (!(az.azimuth >= 0 && az.azimuth <= 360 &&
          el.elevation >= 0 && el.elevation <= 90)) return nullptr;
    easycommResponseAzimuthSprintf(&az, output_);
    if (strcmp(line, output_) != 0) return nullptr;
    easycommResponseElevationSprintf(&el, output_);
    if (strcmp(second, output_) != 0) return nullptr;
    azimuth_ = az;
    elevation_ = el;
    return nullptr;
  }
};

# Risk Score Normalization and Classification Logic

This document explains the logic used to convert an absolute prediction score (probability) and a model-specific optimal threshold into a unified, comparable, and interpretable risk score and risk class.

## Overview

Different predictive models may have different optimal thresholds for classifying risk. To enable comparison across models and to provide a standardized interpretation, we normalize the raw prediction score relative to its optimal threshold. This normalization produces a value on a scale from **-1 to +1**, where:
- **-1** means the score is much lower than the threshold (very low risk)
- **0** means the score is exactly at the threshold (moderate risk)
- **+1** means the score is much higher than the threshold (very high risk)

## Normalization Formula

Given:
- `score`: The raw prediction score (between 0 and 1). It is the model's output.
- `optimal_threshold`: The model-specific threshold (between 0 and 1)

The normalized risk position is calculated as follows:

- If `score >= optimal_threshold`:
  $$
  \text{normalized} = \frac{\text{score} - \text{optimal\_threshold}}{\max(1.0 - \text{optimal\_threshold}, 1\times10^{-12})}
  $$
  (Here, the threshold value is always mapped to 0 on the normalized scale. The maximum possible score, 1.0, is mapped to +1. This means that any score above the threshold is scaled between 0 and +1, with 1.0 representing the highest possible risk.)

- If `score < optimal_threshold`:
  $$
  \text{normalized} = \frac{\text{score} - \text{optimal\_threshold}}{\max(\text{optimal\_threshold}, 1\times10^{-12})}
  $$
  (Similarly, the threshold value is mapped to 0, and the minimum possible score, 0.0, is mapped to -1. This means that any score below the threshold is scaled between 0 and -1, with 0.0 representing the lowest possible risk.)

This ensures the normalized score always falls in the range [-1, 1], regardless of the threshold value.

## Risk Class Mapping

The normalized score is then mapped to a qualitative risk class:

| Normalized Score Range | Risk Class         |
|-----------------------|-------------------|
| $\leq -0.75$          | very low risk     |
| $\leq -0.25$          | low risk          |
| $< 0.25$              | moderate risk     |
| $< 0.75$              | high risk         |
| $\geq 0.75$           | very high risk    |

## Summary

- **Input:** Absolute prediction score and model-specific optimal threshold
- **Process:** Normalize score to [-1, 1] using the formulas above
- **Output:** Comparable normalized score and mapped risk class

This approach allows for consistent interpretation and comparison of risk predictions across different models, regardless of their individual thresholds.

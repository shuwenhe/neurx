package main
func main() int {
    float[] matrix = float[]{1.0, 2.0, 3.0, 4.0}
    float[] input = float[]{2.0, 3.0}
    float[] out = reference_matvec(matrix, input, 2, 2)
    if len(out) != 2 || out[0] != 8.0 || out[1] != 18.0 { return 1 }
    float[] added = reference_residual(input, float[]{3.0, 4.0})
    if len(added) != 2 || added[0] != 5.0 || added[1] != 7.0 { return 2 }
    float precise = 16777216.0 + 1.0
    if precise != 16777217.0 { return 3 }
    int[] order = reference_top_k(float[]{3.0, 3.0, -1.0, 5.0}, 3)
    if len(order) != 3 || order[0] != 3 || order[1] != 0 || order[2] != 1 { return 4 }
    if len(reference_top_k(float[]{1.0}, 2)) != 0 { return 5 }
    float[] probs = reference_softmax(float[]{1000.0, 1000.0})
    if len(probs) != 2 || probs[0] != 0.5 || probs[1] != 0.5 { return 6 }
    float silu = reference_silu(1.0)
    if silu < 0.7310585786299 || silu > 0.7310585786301 { return 7 }
    float[] expert = reference_expert(float[]{1.0}, float[]{1.0}, float[]{1.0}, float[]{2.0}, 1)
    if len(expert) != 1 || expert[0] < 1.4621171572598 || expert[0] > 1.4621171572602 { return 8 }
    return 0
}

func reference_matvec(float[] matrix, float[] input, int rows, int columns) float[] {
    float[] output = float[]{}
    if rows <= 0 || columns <= 0 || len(input) != columns || len(matrix) != rows * columns { return output }
    int row = 0
    for row < rows {
        float sum = 0.0
        int column = 0
        for column < columns {
            sum = sum + matrix[row * columns + column] * input[column]
            column = column + 1
        }
        output = append(output, sum)
        row = row + 1
    }
    output
}

func reference_residual(float[] input, float[] residual) float[] {
    float[] output = float[]{}
    if len(input) != len(residual) { return output }
    int i = 0
    for i < len(input) {
        output = append(output, input[i] + residual[i])
        i = i + 1
    }
    output
}

func reference_top_k(float[] scores, int k) int[] {
    int[] selected = int[]{}
    if k <= 0 || k > len(scores) { return selected }
    int count = 0
    for count < k {
        int best = -1
        int i = 0
        for i < len(scores) {
            bool already = false
            int j = 0
            for j < len(selected) {
                if selected[j] == i { already = true }
                j = j + 1
            }
            if !already {
                if best < 0 { best = i } else if scores[i] > scores[best] { best = i }
            }
            i = i + 1
        }
        selected = append(selected, best)
        count = count + 1
    }
    selected
}

func reference_exp_nonpositive(float x) float {
    if x < -745.0 { return 0.0 }
    int halvings = 0
    for x < -0.5 {
        x = x * 0.5
        halvings = halvings + 1
    }
    float result = 1.0
    float term = 1.0
    int i = 1
    for i <= 24 {
        term = term * x / (i * 1.0)
        result = result + term
        i = i + 1
    }
    for halvings > 0 {
        result = result * result
        halvings = halvings - 1
    }
    result
}

func reference_silu(float x) float {
    if x >= 0.0 { return x / (1.0 + reference_exp_nonpositive(-x)) }
    float e = reference_exp_nonpositive(x)
    x * e / (1.0 + e)
}

func reference_softmax(float[] logits) float[] {
    float[] output = float[]{}
    if len(logits) == 0 { return output }
    float maximum = logits[0]
    int i = 1
    for i < len(logits) {
        if logits[i] > maximum { maximum = logits[i] }
        i = i + 1
    }
    float sum = 0.0
    i = 0
    for i < len(logits) {
        float value = reference_exp_nonpositive(logits[i] - maximum)
        output = append(output, value)
        sum = sum + value
        i = i + 1
    }
    i = 0
    for i < len(output) {
        output[i] = output[i] / sum
        i = i + 1
    }
    output
}

func reference_expert(float[] input, float[] gate_weights, float[] up_weights, float[] down_weights, int intermediate) float[] {
    float[] gate = reference_matvec(gate_weights, input, intermediate, len(input))
    float[] up = reference_matvec(up_weights, input, intermediate, len(input))
    if len(gate) != intermediate || len(up) != intermediate { return float[]{} }
    float[] hidden = float[]{}
    int i = 0
    for i < intermediate {
        hidden = append(hidden, reference_silu(gate[i]) * up[i])
        i = i + 1
    }
    reference_matvec(down_weights, hidden, len(input), intermediate)
}

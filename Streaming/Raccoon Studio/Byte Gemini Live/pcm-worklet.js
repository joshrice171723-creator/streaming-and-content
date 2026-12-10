class ByteMic extends AudioWorkletProcessor {
    constructor() {
        super();
        this.pcm = new Int16Array(640);
        this.filled = 0;
    }
    process(inputs) {
        const input = inputs[0]?.[0];
        if (!input) return true;
        for (const value of input) {
            this.pcm[this.filled++] = Math.max(-1, Math.min(1, value)) * 32767;
            if (this.filled === this.pcm.length) {
                this.port.postMessage(this.pcm.buffer, [this.pcm.buffer]);
                this.pcm = new Int16Array(640);
                this.filled = 0;
            }
        }
        return true;
    }
}
registerProcessor('byte-mic', ByteMic);

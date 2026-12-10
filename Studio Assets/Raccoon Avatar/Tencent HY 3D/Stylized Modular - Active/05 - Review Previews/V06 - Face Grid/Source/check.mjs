// Exercise the local tracker that opens from the review folder.
process.argv.push('--installed');
await import('./verify-tracker.mjs');

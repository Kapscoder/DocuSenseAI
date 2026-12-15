let formatFlags = {
    strongStarted: false,
    emStarted: false
};

function resetFlags() {
    for (let key in formatFlags) {
        formatFlags[key] = false;
    }
}

function formatResponse(chunk) {
    let index = 0;
    let output = "";
    let lastIndex = 0; // Track the last index after processing markers

    while (index < chunk.length) {
        if (chunk[index] === '*' && index + 1 < chunk.length && chunk[index + 1] === '*') {
            // Append the text before the marker
            output += chunk.substring(lastIndex, index);

            // Toggle strong tag
            if (!formatFlags.strongStarted) {
                output += "<strong>";
                formatFlags.strongStarted = true;
            } else {
                output += "</strong>";
                formatFlags.strongStarted = false;
            }
            index += 2; // Skip the "**"
            lastIndex = index; // Update lastIndex to current position
        } else if (chunk[index] === '*' && (index === 0 || chunk[index - 1] !== '*')) { // Handle "*" for em, ensuring it's not part of "**"
            // Append the text before the marker
            output += chunk.substring(lastIndex, index);

            // Toggle em tag
            if (!formatFlags.emStarted) {
                output += "<em>";
                formatFlags.emStarted = true;
            } else {
                output += "</em>";
                formatFlags.emStarted = false;
            }
            index++; // Move past the "*"
            lastIndex = index; // Update lastIndex to current position
        } else {
            index++;
        }
    }

    // Append any remaining text after the last marker
    if (lastIndex < chunk.length) {
        output += chunk.substring(lastIndex);
    }

    // Close any tags still open at the end of the chunk
    if (formatFlags.strongStarted) {
        output += "</strong>";
        formatFlags.strongStarted = false;
    }
    if (formatFlags.emStarted) {
        output += "</em>";
        formatFlags.emStarted = false;
    }

    return output;
}

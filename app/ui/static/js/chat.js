const serverUrl = 'ws://10.10.112.25:9099'; // WebSocket server URL
let socket = new WebSocket(serverUrl);

socket.onopen = function (e) {
    console.log("Connection established! Please send your message.");
};

socket.onerror = function (error) {
    console.error("WebSocket Error " + error);
};

socket.onmessage = function (event) {
    console.log("Message from server ", event.data);
    let chatBox = document.getElementById('chatBox');
    chatBox.innerHTML += '<div>Server: ' + event.data + '</div>'; // Display the server response in the chat box
};

socket.onclose = function (event) {
    if (event.wasClean) {
        console.log(`Connection closed cleanly, code=${event.code}, reason=${event.reason}`);
    } else {
        console.log('Connection died');
    }
};

function sendMessage() {
    let message = document.getElementById('messageInput').value;
    if (!message) {
        return;
    }
    socket.send(message); // Send the message to the server via WebSocket
    document.getElementById('chatBox').innerHTML += '<div>You: ' + message + '</div>'; // Display the sent message in the chat box
    document.getElementById('messageInput').value = ''; // Clear the input field
}

window.onbeforeunload = function () {
    socket.close(); // Ensure the WebSocket is closed when the user leaves the page
};
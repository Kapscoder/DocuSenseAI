class WebSocketHandler {
    constructor(url, msg_type=null, source_id, convo_id, user_id, onMessageCallback= null, onCloseCallback= null, onErrorCallback= null) {
        this.url = url;
        this.connection_type = msg_type;
        this.source_id = source_id;
        this.convo_id = convo_id;
        this.user_id = user_id;
        this.socket = null;
        this.onMessageCallback = onMessageCallback;
        this.onCloseCallback = onCloseCallback;
        this.onErrorCallback = onErrorCallback;
       

        this.connect();
    }

    connect() {
        this.socket = new WebSocket(this.url);

        this.socket.onopen = () => {
            console.log('WebSocket connection opened inside class onopen');
           
            if (this.connection_type == 'init') {
                this.sendMessage({ msgtype: 'init', message: '', userid: this.user_id, convoid: this.convo_id, promptid: 0, src: this.source_id });

            } else if (this.connection_type == 'preload') {
                this.sendMessage({ msgtype: 'preload', message: '', userid: this.user_id, convoid: this.convo_id, promptid: 0, src: this.source_id });

            }
            
        };


        this.socket.onmessage = (event) => {
           
            if (this.onMessageCallback) {
                this.onMessageCallback(event); 
            }
        };

        this.socket.onclose = (event) => {
            console.log('WebSocket connection closed', event.reason);
            if (this.onCloseCallback) {
                this.onCloseCallback(event);
            }
        };

        this.socket.onerror = (error) => {
            console.error('WebSocket error:', error);
            if (this.onErrorCallback) {
                this.onErrorCallback(error); 
            }
        };
    }

    sendMessage(message) {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify(message));
        } else {
            console.error('WebSocket is not open. Unable to send message.');
        }
    }

    close() {
        if (this.socket) {
            this.socket.close();
        }
    }
}


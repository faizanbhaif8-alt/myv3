const messagesDiv = document.getElementById('messages');
const userInput = document.getElementById('userInput');
const sendBtn = document.getElementById('sendBtn');
const newProjectBtn = document.getElementById('newProjectBtn');
const historyList = document.getElementById('historyList');

// Load history from localStorage
let commandHistory = JSON.parse(localStorage.getItem('cmdHistory') || '[]');

function renderHistory() {
    historyList.innerHTML = '';
    commandHistory.slice().reverse().forEach((cmd, idx) => {
        const div = document.createElement('div');
        div.className = 'history-item';
        div.innerText = cmd.length > 50 ? cmd.slice(0, 50) + '...' : cmd;
        div.onclick = () => {
            userInput.value = cmd;
            sendCommand(cmd);
        };
        historyList.appendChild(div);
    });
}

function addToHistory(cmd) {
    commandHistory.unshift(cmd);
    if (commandHistory.length > 20) commandHistory.pop();
    localStorage.setItem('cmdHistory', JSON.stringify(commandHistory));
    renderHistory();
}

function addMessage(text, sender) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `message ${sender}`;
    msgDiv.innerText = text;
    messagesDiv.appendChild(msgDiv);
    messagesDiv.scrollTop = messagesDiv.scrollHeight;
}

function showTyping() {
    const typingDiv = document.createElement('div');
    typingDiv.className = 'message bot';
    typingDiv.id = 'typingIndicator';
    typingDiv.innerText = '🤔 AI is thinking...';
    messagesDiv.appendChild(typingDiv);
    messagesDiv.scrollTop = messagesDiv.scrollHeight;
}

function hideTyping() {
    const typing = document.getElementById('typingIndicator');
    if (typing) typing.remove();
}

async function sendCommand(cmd) {
    if (!cmd.trim()) return;
    addMessage(cmd, 'user');
    addToHistory(cmd);
    userInput.value = '';
    showTyping();

    try {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: cmd })
        });
        const data = await response.json();
        hideTyping();
        if (data.response) {
            addMessage(data.response, 'bot');
        } else if (data.error) {
            addMessage(`❌ Error: ${data.error}`, 'bot');
        }
    } catch (err) {
        hideTyping();
        addMessage(`⚠️ Network error: ${err.message}`, 'bot');
    }
}

sendBtn.addEventListener('click', () => sendCommand(userInput.value));
userInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') sendCommand(userInput.value);
});

newProjectBtn.addEventListener('click', () => {
    userInput.value = 'Create a new Python Flask web app with a basic hello world and a /health endpoint';
    sendCommand(userInput.value);
});

renderHistory();
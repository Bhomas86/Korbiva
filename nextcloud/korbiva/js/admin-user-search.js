document.addEventListener('DOMContentLoaded', () => {
    const input = document.getElementById('korbiva-uid')
    if (!input) {
        return
    }

    const suggestions = document.getElementById('korbiva-user-suggestions')
    const status = document.getElementById('korbiva-user-search-status')
    const groupId = input.form.elements.namedItem('groupId').value
    const requestToken = input.form.elements.namedItem('requesttoken').value
    let timer
    let pending

    function clearSearch() {
        clearTimeout(timer)
        pending?.abort()
        suggestions.replaceChildren()
        suggestions.hidden = true
        status.textContent = ''
    }

    input.addEventListener('input', () => {
        clearSearch()
        const query = input.value.trim()
        if (Array.from(query).length < 2) {
            return
        }

        timer = setTimeout(async () => {
            const controller = new AbortController()
            pending = controller
            const url = new URL(input.dataset.searchUrl, window.location.href)
            url.searchParams.set('groupId', groupId)
            url.searchParams.set('query', query)

            try {
                const response = await fetch(url, {
                    headers: { Accept: 'application/json', requesttoken: requestToken },
                    signal: controller.signal,
                })
                if (!response.ok) {
                    throw new Error('User search failed')
                }
                const { users } = await response.json()
                if (controller.signal.aborted) {
                    return
                }

                for (const { uid, name } of users) {
                    const item = document.createElement('li')
                    const select = document.createElement('button')
                    select.type = 'button'
                    select.textContent = name === uid ? uid : `${name} (${uid})`
                    select.addEventListener('click', () => {
                        input.value = uid
                        input.focus()
                        clearSearch()
                    })
                    item.append(select)
                    suggestions.append(item)
                }
                suggestions.hidden = users.length === 0
                status.textContent = users.length === 0 ? 'Keine passenden Konten gefunden.' : ''
            } catch {
                if (!controller.signal.aborted) {
                    status.textContent = 'Die Benutzersuche ist gerade nicht verfügbar.'
                }
            }
        }, 250)
    })

    input.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            clearSearch()
        }
    })
})

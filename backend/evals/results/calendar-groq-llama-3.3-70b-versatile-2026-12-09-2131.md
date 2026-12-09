# Calendar flows, 2026-12-09 21:31 (Africa/Cairo, today Wednesday)

Model: groq:llama-3.3-70b-versatile

0 of 15 messages passed, 0 model calls.

| Flow | Message | Result | Seconds |
|---|---|---|---|
| english | Add a dentist appointment on Monday at 4pm, dinner with Sara on Friday at 8pm and football on Saturday at 5pm | FAIL: error: NotFoundError: Error code: 404 - {'error': {'message': 'The model `llama-3.3-70b-versatile` does not exist or you do not have access to it.', 'type': 'invalid_request_error', 'code': 'model_not_found'}} | 0.5 |
| arabic | ضيفلي درس سواقة يوم الاتنين الساعة ٦ المسا، وعشا مع خالد يوم الخميس الساعة ٩ بالليل، وسباحة يوم السبت الساعة ٤ العصر | FAIL: error: NotFoundError: Error code: 404 - {'error': {'message': 'The model `llama-3.3-70b-versatile` does not exist or you do not have access to it.', 'type': 'invalid_request_error', 'code': 'model_not_found'}} | 0.2 |
| mixed | Add a team standup on Monday at 9:30am, a yoga class on Thursday at 6pm and a book club on Saturday at 7pm | FAIL: error: NotFoundError: Error code: 404 - {'error': {'message': 'The model `llama-3.3-70b-versatile` does not exist or you do not have access to it.', 'type': 'invalid_request_error', 'code': 'model_not_found'}} | 0.1 |

## english

- **User:** Add a dentist appointment on Monday at 4pm, dinner with Sara on Friday at 8pm and football on Saturday at 5pm
- **Sarjy:** 
- **Problems:** error: NotFoundError: Error code: 404 - {'error': {'message': 'The model `llama-3.3-70b-versatile` does not exist or you do not have access to it.', 'type': 'invalid_request_error', 'code': 'model_not_found'}}

```
no tool calls
```

Calendar after:
- Groceries | 2026-12-12 (Saturday) 10:00 to 11:00
- Lunch with mom | 2026-12-13 (Sunday) 14:00 to 15:00

## arabic

- **User:** ضيفلي درس سواقة يوم الاتنين الساعة ٦ المسا، وعشا مع خالد يوم الخميس الساعة ٩ بالليل، وسباحة يوم السبت الساعة ٤ العصر
- **Sarjy:** 
- **Problems:** error: NotFoundError: Error code: 404 - {'error': {'message': 'The model `llama-3.3-70b-versatile` does not exist or you do not have access to it.', 'type': 'invalid_request_error', 'code': 'model_not_found'}}

```
no tool calls
```

Calendar after:
- السوق | 2026-12-12 (Saturday) 10:00 to 11:00
- غدا مع ماما | 2026-12-13 (Sunday) 14:00 to 15:00

## mixed

- **User:** Add a team standup on Monday at 9:30am, a yoga class on Thursday at 6pm and a book club on Saturday at 7pm
- **Sarjy:** 
- **Problems:** error: NotFoundError: Error code: 404 - {'error': {'message': 'The model `llama-3.3-70b-versatile` does not exist or you do not have access to it.', 'type': 'invalid_request_error', 'code': 'model_not_found'}}

```
no tool calls
```

Calendar after:
- Car wash | 2026-12-12 (Saturday) 10:00 to 11:00
- Brunch with Hala | 2026-12-13 (Sunday) 11:00 to 12:00

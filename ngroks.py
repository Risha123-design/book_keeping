from pyngrok import ngrok

# Replace YOUR_AUTHTOKEN with the token you copied
ngrok.set_auth_token("37U2rtuJN5UevjtrwfFUDTJzVfU_86dzW7uubdQf7Q4ir4Ge8")

# Now start the tunnel
public_url = ngrok.connect(8000)
print(public_url)


input("Press ENTER to stop ngrok...\n")